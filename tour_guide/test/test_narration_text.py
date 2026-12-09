"""Tests for what the commentary screen shows."""

from tour_guide.narration_text import DisplayState


def feed(*messages):
    state = DisplayState()
    for message in messages:
        state.on_status(message)
    return state


def test_starts_out_getting_ready():
    assert DisplayState().headline == 'Getting ready...'
    assert feed('waiting for Nav2').headline == 'Getting ready...'


def test_plan_and_driving():
    state = feed('tour plan: Welcome desk -> Loading dock, skipping Main aisle',
                 'undocking', 'driving to Welcome desk')
    assert state.headline == 'Follow me to: Welcome desk'
    assert state.footer()[0] == 'Plan: Welcome desk -> Loading dock, skipping Main aisle'


def test_arrival_shows_the_narration():
    state = feed('driving to Welcome desk', 'at Welcome desk: Hello: welcome to the lab.')
    assert state.headline == 'Welcome desk'
    assert state.narration == 'Hello: welcome to the lab.'
    assert state.visited == ['Welcome desk']


def test_retry_and_return_to_dock():
    assert feed('driving to Main aisle (attempt 2/2)').headline == 'Follow me to: Main aisle'
    state = feed('at A: narration', 'driving to dock approach')
    assert state.headline == 'Heading back to the dock' and state.narration == ''
    assert feed('docking', 'docked').headline == 'Back on the dock'


def test_replan_and_low_battery_notes():
    state = feed('tour plan: A -> B -> C', 'at A: hi',
                 'battery 50 % vs 70 % predicted: replanning', 'new plan: C')
    assert state.plan == 'C'
    assert 'shortened' in state.note
    state = feed('tour plan: A -> B -> C, skipping D', 'at A: hi', 'new plan: C -> B')
    assert 'still fit' in state.note
    assert 'shortened' in feed('tour plan: A -> B', 'new plan: return to dock').note
    assert 'low' in feed('battery at 18 %, at or below the reserve: ending the tour early').note


def test_finish():
    state = feed('tour finished: visited A; failed none; skipped B; not_reached none')
    assert state.headline.startswith('Tour complete')


def test_battery_reading():
    state = DisplayState()
    state.on_battery(0.724)
    assert state.footer() == ['Battery: 72 %']
    state.on_battery(float('nan'))
    assert round(state.battery_pct) == 72


def test_terminal_lines_wrap():
    state = feed('at Lab: ' + 'word ' * 40)
    lines = state.lines(width=40)
    assert 'LAB' in lines
    assert all(len(line) <= 40 for line in lines)
