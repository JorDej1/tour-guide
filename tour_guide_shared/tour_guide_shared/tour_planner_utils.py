"""Pure helpers for converting Nav2 paths and cost estimates into leg costs."""

import math
from typing import Iterable, Tuple

from tour_guide_shared.tour_planner_logic import LegCost


def path_length(points: Iterable[Tuple[float, float]]) -> float:
    """Return the planar length of a path from its ordered x/y points."""
    coordinates = list(points)
    if not coordinates:
        raise ValueError('A path must contain at least one pose.')
    if any(
            not math.isfinite(x) or not math.isfinite(y)
            for x, y in coordinates):
        raise ValueError('Path coordinates must be finite.')

    return math.fsum(
        math.hypot(next_x - x, next_y - y)
        for (x, y), (next_x, next_y) in zip(
            coordinates, coordinates[1:]))


def make_leg_cost(
        budget_type: str, distance_m: float, duration_s: float,
        battery_pct: float) -> LegCost:
    """Create a route-leg cost using the selected budget's units."""
    for name, value in (
            ('distance_m', distance_m),
            ('duration_s', duration_s),
            ('battery_pct', battery_pct)):
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not math.isfinite(value) or value < 0):
            raise ValueError(f'{name} must be a finite, non-negative number.')

    if budget_type not in ('none', 'battery', 'time'):
        raise ValueError('budget_type must be "none", "battery", or "time".')

    budget_cost = battery_pct if budget_type == 'battery' else duration_s
    return LegCost(budget=budget_cost, battery_pct=battery_pct)
