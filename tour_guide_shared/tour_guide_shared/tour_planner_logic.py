"Select a priority-maximizing tour from precomputed leg costs."

from dataclasses import dataclass
import math
from typing import List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class LegCost:
    "Cost of one leg in the active budget unit and battery percentage points."
    budget: float
    battery_pct: float


@dataclass(frozen=True)
class TourPlan:
    "Selected stop indices and the cost of the route, including its dock return."
    ordered_indices: Tuple[int, ...]
    skipped_indices: Tuple[int, ...]
    budget_cost: float
    battery_pct: float


@dataclass(frozen=True)
class _RouteLabel:
    budget_cost: float
    battery_pct: float
    route: Tuple[int, ...]


def select_tour(
        names: Sequence[str],
        priorities: Sequence[int],
        order_hints: Sequence[str],
        start_costs: Sequence[LegCost],
        leg_costs: Sequence[Sequence[LegCost]],
        return_costs: Sequence[LegCost],
        direct_return_cost: LegCost,
        budget: Optional[float]) -> TourPlan:
    """Find a feasible route maximizing priority sum, including the dock return.

    ``budget`` and each leg's ``budget`` field must use the same unit: seconds
    for a time budget or percentage points for a battery budget. Each leg also
    carries its battery cost so the result can report an estimate to the
    executive. Selected ``first`` stops precede ordinary stops, which precede
    selected ``last`` stops.
    """
    count = len(names)
    _validate_inputs(
        names, priorities, order_hints, start_costs,
        leg_costs, return_costs, direct_return_cost, budget)

    if count == 0:
        return TourPlan((), (), direct_return_cost.budget,
                        direct_return_cost.battery_pct)

    ranks = [{'first': 0, '': 1, 'last': 2}[hint] for hint in order_hints]
    full_mask = (1 << count) - 1
    states = {}

    for index in range(count):
        label = _RouteLabel(
            start_costs[index].budget,
            start_costs[index].battery_pct,
            (index,))
        if budget is None or label.budget_cost <= budget:
            states[(1 << index, index)] = [label]

    plans = []
    if budget is not None and direct_return_cost.budget <= budget:
        plans.append(TourPlan(
            (), tuple(range(count)), direct_return_cost.budget,
            direct_return_cost.battery_pct))

    for mask in range(1, full_mask + 1):
        for last in range(count):
            labels = states.get((mask, last), ())
            for label in labels:
                if budget is None:
                    if mask == full_mask:
                        plans.append(_complete_route(label, return_costs[last]))
                else:
                    complete = _complete_route(label, return_costs[last])
                    if complete.budget_cost <= budget:
                        plans.append(complete)

                for next_index in range(count):
                    bit = 1 << next_index
                    if mask & bit or ranks[next_index] < ranks[last]:
                        continue

                    next_leg = leg_costs[last][next_index]
                    next_label = _RouteLabel(
                        label.budget_cost + next_leg.budget,
                        label.battery_pct + next_leg.battery_pct,
                        label.route + (next_index,))
                    if budget is not None and next_label.budget_cost > budget:
                        continue

                    key = (mask | bit, next_index)
                    frontier = states.setdefault(key, [])
                    _insert_pareto_label(frontier, next_label)

    if not plans:
        return TourPlan(
            (), tuple(range(count)), direct_return_cost.budget,
            direct_return_cost.battery_pct)

    if budget is None:
        chosen = min(
            plans,
            key=lambda plan: (
                plan.budget_cost, plan.battery_pct,
                tuple(names[index] for index in plan.ordered_indices)))
    else:
        chosen = min(
            plans,
            key=lambda plan: (
                -sum(priorities[index] for index in plan.ordered_indices),
                -len(plan.ordered_indices), plan.battery_pct,
                plan.budget_cost,
                tuple(names[index] for index in plan.ordered_indices)))

    selected = set(chosen.ordered_indices)
    skipped = tuple(index for index in range(count) if index not in selected)
    return TourPlan(
        chosen.ordered_indices, skipped, chosen.budget_cost,
        chosen.battery_pct)


def _complete_route(label, return_cost):
    return TourPlan(
        label.route, (),
        label.budget_cost + return_cost.budget,
        label.battery_pct + return_cost.battery_pct)


def _insert_pareto_label(frontier: List[_RouteLabel], candidate: _RouteLabel):
    "Keep cost trade-offs needed when time and battery budgets differ."
    for existing in frontier:
        if _dominates(existing, candidate):
            if (existing.budget_cost == candidate.budget_cost
                    and existing.battery_pct == candidate.battery_pct
                    and candidate.route < existing.route):
                frontier.remove(existing)
                break
            return

    frontier[:] = [
        existing for existing in frontier
        if not _dominates(candidate, existing)]
    frontier.append(candidate)


def _dominates(left: _RouteLabel, right: _RouteLabel) -> bool:
    return (left.budget_cost <= right.budget_cost
            and left.battery_pct <= right.battery_pct)


def _validate_inputs(
        names, priorities, order_hints, start_costs, leg_costs, return_costs,
        direct_return_cost, budget):
    count = len(names)
    if not all(len(values) == count for values in (
            priorities, order_hints, start_costs, return_costs, leg_costs)):
        raise ValueError('Stop data and cost matrix dimensions must match.')
    if (any(not isinstance(name, str) or not name for name in names)
            or len(set(names)) != count):
        raise ValueError('Stop names must be non-empty and unique.')
    if any(isinstance(priority, bool) or not isinstance(priority, int)
           for priority in priorities):
        raise ValueError('Stop priorities must be integers.')
    if any(hint not in ('', 'first', 'last') for hint in order_hints):
        raise ValueError('Order hints must be "", "first", or "last".')
    if any(len(row) != count for row in leg_costs):
        raise ValueError('The leg cost matrix must be square.')
    if budget is not None and not _is_finite_non_negative(budget):
        raise ValueError('Budget must be a finite, non-negative number or None.')

    all_costs = [direct_return_cost]
    all_costs.extend(start_costs)
    all_costs.extend(return_costs)
    all_costs.extend(cost for row in leg_costs for cost in row)
    for cost in all_costs:
        if (not isinstance(cost, LegCost)
                or not _is_finite_non_negative(cost.budget)
                or not _is_finite_non_negative(cost.battery_pct)):
            raise ValueError('Leg costs must be finite and non-negative.')


def _is_finite_non_negative(value) -> bool:
    return (not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value)
            and value >= 0)
