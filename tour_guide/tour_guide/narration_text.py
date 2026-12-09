"""
What the commentary screen shows, worked out from the executive's messages.

No ROS here
"""

from dataclasses import dataclass, field
import re
import textwrap
from typing import List, Optional

TITLE = 'TurtleBot Tour Guide'


@dataclass
class DisplayState:
    """Everything the screen shows; update it with the on_* methods."""

    headline: str = 'Getting ready...'
    narration: str = ''
    plan: str = ''
    note: str = ''
    status: str = ''
    battery_pct: Optional[float] = None
    visited: List[str] = field(default_factory=list)
    planned: List[str] = field(default_factory=list)

    def on_status(self, text: str) -> None:
        """Update from one /tour/status message."""
        text = text.strip()
        self.status = text
        if text.startswith('tour plan: '):
            self.plan = text[len('tour plan: '):]
            self.planned = _stop_names(self.plan)
        elif text.startswith('new plan: '):
            self.plan = text[len('new plan: '):]
            remaining = [name for name in self.planned if name not in self.visited]
            self.planned = _stop_names(self.plan)
            if len(self.planned) < len(remaining):
                self.note = 'Battery is draining faster than expected, so the tour was shortened.'
            else:
                self.note = 'Battery checked again: all remaining stops still fit.'
        elif text == 'undocking':
            self.headline = 'Starting the tour'
        elif text.startswith('driving to '):
            label = re.sub(r' \(attempt \d+/\d+\)$', '', text[len('driving to '):])
            if label == 'dock approach':
                self.headline = 'Heading back to the dock'
            else:
                self.headline = f'Follow me to: {label}'
            self.narration = ''
        elif text.startswith('at ') and ': ' in text:
            name, narration = text[len('at '):].split(': ', 1)
            self.on_stop(name, narration)
        elif text.startswith('could not reach '):
            self.note = f'Could not reach {text[len("could not reach "):].split(",")[0]}.'
        elif text in ('returning to dock', 'docking'):
            self.headline = 'Heading back to the dock'
            self.narration = ''
        elif text == 'docked':
            self.headline = 'Back on the dock'
        elif text.startswith('tour finished'):
            self.headline = 'Tour complete. Thank you for visiting!'
            self.narration = ''
        elif 'ending the tour early' in text:
            self.note = 'Battery is low, so the tour is ending early.'
        elif text == 'waiting for Nav2':
            self.headline = 'Getting ready...'

    def on_stop(self, name: str, narration: str) -> None:
        """Update when the robot arrives at a stop."""
        self.headline = name
        self.narration = narration
        if name not in self.visited:
            self.visited.append(name)

    def on_battery(self, percentage: float) -> None:
        """Update from a BatteryState percentage on the 0-1 scale."""
        if percentage == percentage and 0.0 <= percentage <= 1.0:  # skips NaN
            self.battery_pct = percentage * 100.0

    def footer(self) -> List[str]:
        """Return the small print: plan, battery and any note."""
        lines = []
        if self.plan:
            lines.append(f'Plan: {self.plan}')
        if self.battery_pct is not None:
            lines.append(f'Battery: {self.battery_pct:.0f} %')
        if self.note:
            lines.append(self.note)
        return lines

    def lines(self, width: int = 70) -> List[str]:
        """Return the whole screen as text lines for a terminal."""
        rule = '=' * width
        out = [rule, TITLE.center(width), rule, '', self.headline.upper(), '']
        if self.narration:
            out += textwrap.wrap(self.narration, width) + ['']
        out += ['-' * width]
        for line in self.footer():
            out += textwrap.wrap(line, width)
        out.append(rule)
        return out


def _stop_names(plan: str) -> List[str]:
    """Return the stop names in a plan line like 'A -> B, skipping C'."""
    stops = plan.split(', skipping ')[0].strip()
    if stops in ('', '(no stops)', 'return to dock'):
        return []
    return [name.strip() for name in stops.split(' -> ')]
