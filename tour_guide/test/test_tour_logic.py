"""Unit tests for tour_guide.tour_logic."""

import pytest

from tour_guide.tour_logic import (
    Decision, conservative_battery_pct, fallback_order, load_stops_yaml,
    StopSpec, TourSequencer)


def write_yaml(tmp_path, text):
    path = tmp_path / 'stops.yaml'
    path.write_text(text)
    return str(path)


def test_load_stops_reads_fields_and_defaults(tmp_path):
    path = write_yaml(tmp_path, """
stops:
  - name: Lab entrance
    x: 1.2
    y: -0.5
    yaw: 1.57
    priority: 3
    stop_time_seconds: 20
    narration: Welcome.
    order: first
  - name: Shelf
    x: 4
    y: 2
    yaw: 0.0
    priority: 1
    narration: Shelves.
""")
    stops = load_stops_yaml(path)
    assert [s.name for s in stops] == ['Lab entrance', 'Shelf']
    assert stops[0].priority == 3 and stops[0].order == 'first'
    assert stops[0].stop_time_seconds == 20.0
    assert stops[1].stop_time_seconds == 0.0 and stops[1].order == '' and stops[1].tag_id == -1


def test_load_stops_reports_missing_fields(tmp_path):
    path = write_yaml(tmp_path, 'stops:\n  - name: A\n    x: 1\n')
    with pytest.raises(ValueError, match='missing required fields: y'):
        load_stops_yaml(path)


def test_load_stops_rejects_bad_order_and_duplicates(tmp_path):
    stop = '{name: A, x: 0, y: 0, yaw: 0, priority: 1, narration: hi'
    bad_order = write_yaml(tmp_path, f'stops:\n  - {stop}, order: middle}}\n')
    with pytest.raises(ValueError, match='order must be'):
        load_stops_yaml(bad_order)
    duplicate = write_yaml(tmp_path, f'stops:\n  - {stop}}}\n  - {stop}}}\n')
    with pytest.raises(ValueError, match='duplicate name'):
        load_stops_yaml(duplicate)


def test_fallback_order_respects_first_and_last():
    stops = [StopSpec('B', 0, 0), StopSpec('End', 0, 0, order='last'),
             StopSpec('C', 0, 0), StopSpec('Start', 0, 0, order='first')]
    assert [s.name for s in fallback_order(stops)] == ['Start', 'B', 'C', 'End']


def test_conservative_battery_uses_lowest_available_reading():
    assert conservative_battery_pct(74.0, 35.0) == 35.0
    assert conservative_battery_pct(74.0, None) == 74.0
    assert conservative_battery_pct(None, None) is None


def test_sequencer_walks_plan_in_order():
    seq = TourSequencer()
    seq.start(['A', 'B', 'C'], predicted_cost_pct=None, battery_pct=None)
    assert seq.next_stop() == 'A'
    seq.mark_visited('A')
    seq.mark_failed('B')
    assert seq.next_stop() == 'C'
    seq.mark_visited('C')
    assert seq.next_stop() is None
    assert seq.summary() == {'visited': ['A', 'C'], 'failed': ['B'],
                             'skipped': [], 'not_reached': []}


def test_battery_at_reserve_ends_tour():
    seq = TourSequencer(reserve_pct=20.0)
    seq.start(['A', 'B'], predicted_cost_pct=10.0, battery_pct=80.0)
    seq.mark_visited('A')
    assert seq.check_battery(20.0) is Decision.RETURN_TO_DOCK


def test_battery_on_prediction_continues_and_fast_drain_replans():
    seq = TourSequencer(reserve_pct=20.0, replan_margin_pct=3.0)
    # 3 legs planned, 30 % predicted -> 10 % per leg
    seq.start(['A', 'B'], predicted_cost_pct=30.0, battery_pct=90.0)
    seq.mark_visited('A')
    assert seq.expected_battery_pct() == pytest.approx(80.0)
    assert seq.check_battery(78.0) is Decision.CONTINUE   # within the 3 % margin
    assert seq.check_battery(76.0) is Decision.REPLAN     # 4 % worse than predicted


def test_no_prediction_or_no_battery_never_replans():
    seq = TourSequencer()
    seq.start(['A', 'B'], predicted_cost_pct=None, battery_pct=90.0)
    seq.mark_visited('A')
    assert seq.check_battery(50.0) is Decision.CONTINUE
    assert seq.check_battery(None) is Decision.CONTINUE


def test_last_stop_done_continues_to_dock_even_if_draining_fast():
    seq = TourSequencer()
    seq.start(['A'], predicted_cost_pct=10.0, battery_pct=90.0)
    seq.mark_visited('A')
    assert seq.check_battery(60.0) is Decision.CONTINUE


def test_replan_drops_done_stops_and_records_skips():
    seq = TourSequencer()
    seq.start(['A', 'B', 'C', 'D'], predicted_cost_pct=40.0, battery_pct=90.0)
    seq.mark_visited('A')
    seq.mark_failed('B')
    # new plan repeats A, leaves out C, keeps D; planner reports C skipped
    seq.apply_replan(['A', 'D'], predicted_cost_pct=12.0, battery_pct=70.0, skipped=['C'])
    assert seq.next_stop() == 'D'
    assert seq.skipped == ['C']
    assert seq.expected_battery_pct() == pytest.approx(70.0)
