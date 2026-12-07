"""Tests for priority-aware tour selection."""

import pytest

from tour_guide_shared.tour_planner_logic import LegCost, select_tour


ZERO = LegCost(0.0, 0.0)


def test_selects_the_highest_priority_sum_within_budget():
    costs = [
        [ZERO, LegCost(9, 9), LegCost(9, 9)],
        [LegCost(9, 9), ZERO, LegCost(1, 1)],
        [LegCost(9, 9), LegCost(1, 1), ZERO],
    ]

    plan = select_tour(
        names=['A', 'B', 'C'],
        priorities=[10, 6, 6],
        order_hints=['', '', ''],
        start_costs=[LegCost(5, 5), LegCost(1, 1), LegCost(1, 1)],
        leg_costs=costs,
        return_costs=[LegCost(1, 1)] * 3,
        direct_return_cost=ZERO,
        budget=10,
    )

    assert plan.ordered_indices == (1, 2)
    assert plan.skipped_indices == (0,)
    assert plan.budget_cost == pytest.approx(3)
    assert plan.battery_pct == pytest.approx(3)


def test_budget_includes_return_to_dock():
    plan = select_tour(
        names=['Far', 'Near'],
        priorities=[10, 2],
        order_hints=['', ''],
        start_costs=[LegCost(2, 2), LegCost(2, 2)],
        leg_costs=[[ZERO, LegCost(10, 10)], [LegCost(10, 10), ZERO]],
        return_costs=[LegCost(9, 9), LegCost(1, 1)],
        direct_return_cost=ZERO,
        budget=5,
    )

    assert plan.ordered_indices == (1,)
    assert plan.skipped_indices == (0,)
    assert plan.budget_cost == pytest.approx(3)


def test_order_hints_keep_first_and_last_stops_in_position():
    plan = select_tour(
        names=['End', 'Middle', 'Start'],
        priorities=[1, 1, 1],
        order_hints=['last', '', 'first'],
        start_costs=[LegCost(1, 1)] * 3,
        leg_costs=[[ZERO, ZERO, ZERO] for _ in range(3)],
        return_costs=[LegCost(1, 1)] * 3,
        direct_return_cost=ZERO,
        budget=None,
    )

    assert [plan.ordered_indices.index(i) for i in (2, 1, 0)] == [0, 1, 2]
    assert plan.skipped_indices == ()


def test_without_budget_visits_every_stop_and_minimizes_route_cost():
    plan = select_tour(
        names=['A', 'B'],
        priorities=[1, 1],
        order_hints=['', ''],
        start_costs=[LegCost(5, 5), LegCost(1, 1)],
        leg_costs=[[ZERO, LegCost(1, 1)], [LegCost(1, 1), ZERO]],
        return_costs=[LegCost(1, 1), LegCost(1, 1)],
        direct_return_cost=ZERO,
        budget=None,
    )

    assert plan.ordered_indices == (1, 0)
    assert plan.skipped_indices == ()
    assert plan.budget_cost == pytest.approx(3)


def test_time_budget_keeps_battery_cost_tradeoffs_for_route_tiebreaks():
    plan = select_tour(
        names=['A', 'B'],
        priorities=[1, 1],
        order_hints=['', ''],
        start_costs=[LegCost(1, 8), LegCost(2, 1)],
        leg_costs=[
            [ZERO, LegCost(1, 1)],
            [LegCost(1, 1), ZERO],
        ],
        return_costs=[LegCost(1, 1), LegCost(1, 1)],
        direct_return_cost=ZERO,
        budget=4,
    )

    assert plan.ordered_indices == (1, 0)
    assert plan.budget_cost == pytest.approx(4)
    assert plan.battery_pct == pytest.approx(3)


def test_empty_stop_list_returns_direct_dock_cost():
    plan = select_tour(
        names=[],
        priorities=[],
        order_hints=[],
        start_costs=[],
        leg_costs=[],
        return_costs=[],
        direct_return_cost=LegCost(4, 2),
        budget=10,
    )

    assert plan.ordered_indices == ()
    assert plan.skipped_indices == ()
    assert plan.budget_cost == pytest.approx(4)
    assert plan.battery_pct == pytest.approx(2)


def test_rejects_mismatched_cost_matrix():
    with pytest.raises(ValueError, match='dimensions must match'):
        select_tour(
            names=['A'],
            priorities=[1],
            order_hints=[''],
            start_costs=[ZERO],
            leg_costs=[],
            return_costs=[ZERO],
            direct_return_cost=ZERO,
            budget=10,
        )
