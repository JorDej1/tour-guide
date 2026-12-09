"""Tests for converting Nav2 paths and estimates to planner costs."""

import pytest

from tour_guide_shared.tour_planner_utils import make_leg_cost, path_length


def test_path_length_sums_planar_segments():
    assert path_length([(0.0, 0.0), (3.0, 0.0), (3.0, 4.0)]) == pytest.approx(7.0)


@pytest.mark.parametrize(
    'points',
    [[], [(0.0, float('nan'))], [(float('inf'), 0.0)]],
)
def test_path_length_rejects_empty_or_non_finite_path(points):
    with pytest.raises(ValueError):
        path_length(points)


def test_leg_cost_uses_battery_for_battery_budget():
    cost = make_leg_cost('battery', 4.0, 8.0, 3.5)

    assert cost.budget == pytest.approx(3.5)
    assert cost.battery_pct == pytest.approx(3.5)


@pytest.mark.parametrize('budget_type', ['none', 'time'])
def test_leg_cost_uses_duration_when_budget_is_time_or_unbounded(budget_type):
    cost = make_leg_cost(budget_type, 4.0, 8.0, 3.5)

    assert cost.budget == pytest.approx(8.0)
    assert cost.battery_pct == pytest.approx(3.5)


def test_leg_cost_rejects_invalid_budget_type_or_cost():
    with pytest.raises(ValueError, match='budget_type'):
        make_leg_cost('battery_pct', 4.0, 8.0, 3.5)
    with pytest.raises(ValueError, match='distance_m'):
        make_leg_cost('battery', -1.0, 8.0, 3.5)
