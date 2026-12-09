"""Tour sequencing logic for the tour executive."""

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional

from tour_guide_shared.stop_manager_config import load_stops


@dataclass
class StopSpec:
    """One tour stop."""

    name: str
    x: float
    y: float
    yaw: float = 0.0          # radians
    priority: int = 1         # higher number = higher importance
    stop_time_seconds: float = 0.0  # seconds the commentary stays on screen
    narration: str = ''
    order: str = ''           # '', 'first' or 'last', as defined in the constant
    tag_id: int = -1          # AprilTag id, -1 if none


class Decision(Enum):
    """What the executive should do after finishing a stop."""

    CONTINUE = 'continue'
    REPLAN = 'replan'
    RETURN_TO_DOCK = 'return_to_dock'


def load_stops_yaml(path: str) -> List[StopSpec]:
    """Load a stops file with stop_manager's loader, so both read the same format."""
    return [StopSpec(name=entry['name'], x=float(entry['x']), y=float(entry['y']),
                     yaw=float(entry['yaw']), priority=int(entry['priority']),
                     stop_time_seconds=float(entry['stop_time_seconds']),
                     narration=entry['narration'], order=entry['order'],
                     tag_id=int(entry['tag_id']))
            for entry in load_stops(path)]


def fallback_order(stops: List[StopSpec]) -> List[StopSpec]:
    """Order stops without a planner: 'first' stops, then file order, then 'last' stops."""
    firsts = [stop for stop in stops if stop.order == 'first']
    middles = [stop for stop in stops if stop.order == '']
    lasts = [stop for stop in stops if stop.order == 'last']
    return firsts + middles + lasts


def conservative_battery_pct(*readings: Optional[float]) -> Optional[float]:
    """Return the lowest available battery reading, preserving a safety floor."""
    available = [reading for reading in readings if reading is not None]
    return min(available) if available else None


class TourSequencer:
    """
    Tracks progress through a tour plan and decides when to replan or stop.

    The planner predicts the battery used by the plan. After each stop the sequencer compares the
    battery left with a share of that prediction. If
    the robot is draining faster than predicted by more than
    ``replan_margin_pct``, it asks for a replan and if the battery reaches the
    reserve, tour ends.
    """

    def __init__(self, reserve_pct: float = 20.0, replan_margin_pct: float = 3.0):
        self.reserve_pct = reserve_pct
        self.replan_margin_pct = replan_margin_pct
        self.plan: List[str] = []
        self.visited: List[str] = []
        self.failed: List[str] = []
        self.skipped: List[str] = []
        self._predicted_cost_pct: Optional[float] = None
        self._battery_at_plan_pct: Optional[float] = None
        self._legs_planned = 0
        self._legs_done = 0

    def start(self, plan: List[str], predicted_cost_pct: Optional[float],
              battery_pct: Optional[float], skipped: Optional[List[str]] = None) -> None:
        """Begin a new tour with the planner's (or fallback) ordering."""
        self.visited = []
        self.failed = []
        self.skipped = list(skipped or [])
        self._set_plan(plan, predicted_cost_pct, battery_pct)

    def apply_replan(self, plan: List[str], predicted_cost_pct: Optional[float],
                     battery_pct: Optional[float], skipped: Optional[List[str]] = None) -> None:
        """Replace the rest of the tour, dropping stops already visited or failed."""
        done = set(self.visited) | set(self.failed)
        for name in skipped or []:
            if name not in done and name not in self.skipped:
                self.skipped.append(name)
        remaining = [name for name in plan if name not in done]
        dropped = [name for name in self.remaining if name not in remaining]
        for name in dropped:
            if name not in self.skipped:
                self.skipped.append(name)
        self._set_plan(remaining, predicted_cost_pct, battery_pct)

    def _set_plan(self, plan: List[str], predicted_cost_pct: Optional[float],
                  battery_pct: Optional[float]) -> None:
        self.plan = list(plan)
        self._predicted_cost_pct = predicted_cost_pct
        self._battery_at_plan_pct = battery_pct
        self._legs_planned = len(self.plan) + 1  # every stop, and then plus the return to the dock
        self._legs_done = 0

    @property
    def remaining(self) -> List[str]:
        """Return the stops in the current plan not yet visited or given up on."""
        done = set(self.visited) | set(self.failed)
        return [name for name in self.plan if name not in done]

    def next_stop(self) -> Optional[str]:
        """Return the name of the next stop, or None when the tour is finished."""
        remaining = self.remaining
        return remaining[0] if remaining else None

    def mark_visited(self, name: str) -> None:
        """Record that the robot reached a stop and presented it."""
        self.visited.append(name)
        self._legs_done += 1

    def mark_failed(self, name: str) -> None:
        """Record that the robot could not reach a stop."""
        self.failed.append(name)
        self._legs_done += 1

    def expected_battery_pct(self) -> Optional[float]:
        """Return the battery the plan predicts is left after the legs driven so far."""
        if self._predicted_cost_pct is None or self._battery_at_plan_pct is None:
            return None
        share = self._legs_done / self._legs_planned
        return self._battery_at_plan_pct - self._predicted_cost_pct * share

    def check_battery(self, battery_pct: Optional[float]) -> Decision:
        """Decide what to do after a stop, given the current battery percentage."""
        if battery_pct is None:
            return Decision.CONTINUE
        if battery_pct <= self.reserve_pct:
            return Decision.RETURN_TO_DOCK
        if not self.remaining:
            return Decision.CONTINUE
        expected = self.expected_battery_pct()
        if expected is not None and battery_pct < expected - self.replan_margin_pct:
            return Decision.REPLAN
        return Decision.CONTINUE

    def summary(self) -> Dict[str, List[str]]:
        """Return the visited, failed and skipped stops for the end-of-tour log."""
        return {
            'visited': list(self.visited),
            'failed': list(self.failed),
            'skipped': list(self.skipped),
            'not_reached': self.remaining,
        }
