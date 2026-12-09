"""
Executive layer: the commentary screen on the computer next to the tour.

Stands in for a speaker by displaying highlights.
"""

import os
import shutil
import subprocess
import sys

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, qos_profile_sensor_data, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import BatteryState
from std_msgs.msg import String
from tour_guide.narration_text import DisplayState, TITLE
from tour_guide_interfaces.msg import Stop


class NarrationDisplay(Node):
    """Keeps a DisplayState up to date from the tour topics."""

    def __init__(self):
        super().__init__('narration_display')
        self.declare_parameter('battery_topic', '/battery_state')
        self.declare_parameter('mode', 'auto')
        self.declare_parameter('fullscreen', False)
        self.declare_parameter('speak', False)
        self.state = DisplayState()
        self.changed = True

        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                             reliability=ReliabilityPolicy.RELIABLE)
        self.create_subscription(Stop, '/tour/current_stop', self._on_stop, latched)
        history = QoSProfile(depth=50, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                             reliability=ReliabilityPolicy.RELIABLE)
        self.create_subscription(String, '/tour/status', self._on_status, history)  # catch up
        self.create_subscription(BatteryState, self.get_parameter('battery_topic').value,
                                 self._on_battery, qos_profile_sensor_data)
        self._speaker = self._find_speaker() if self.get_parameter('speak').value else None
        self._last_spoken = ''

    def _on_stop(self, msg: Stop) -> None:
        if msg.name != self._last_spoken:
            self._last_spoken = msg.name
            self._say(msg.narration)
        self.state.on_stop(msg.name, msg.narration)
        self.changed = True

    def _on_status(self, msg: String) -> None:
        self.state.on_status(msg.data)
        self.changed = True

    def _on_battery(self, msg: BatteryState) -> None:
        before = self.state.battery_pct
        self.state.on_battery(msg.percentage)
        if before is None or round(before) != round(self.state.battery_pct or 0.0):
            self.changed = True

    def _find_speaker(self):
        for command in (['spd-say', '--wait'], ['espeak-ng'], ['espeak']):
            if shutil.which(command[0]):
                return command
        self.get_logger().warn('speak is on but neither spd-say nor espeak-ng is installed')
        return None

    def _say(self, text: str) -> None:
        if self._speaker and text:
            subprocess.Popen(self._speaker + [text], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)


class TerminalView:
    """Redraws the screen in the terminal whenever something changes."""

    def run(self, node: NarrationDisplay) -> None:
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.2)
            if node.changed:
                node.changed = False
                width = min(shutil.get_terminal_size((80, 24)).columns, 100) - 2
                sys.stdout.write('\033[2J\033[H' + '\n'.join(node.state.lines(width)) + '\n')
                sys.stdout.flush()


class WindowView:
    """A large-print window, for a screen the tour group can read."""

    def __init__(self, fullscreen: bool):
        import tkinter as tk
        self._tk = tk
        self.root = tk.Tk()
        self.root.title(TITLE)
        self.root.configure(bg='#10141c')
        self.root.geometry('1000x600')
        if fullscreen:
            self.root.attributes('-fullscreen', True)
        self.root.bind('<Escape>', lambda _event: self.root.attributes('-fullscreen', False))

        def label(size, colour, weight='normal'):
            widget = tk.Label(self.root, bg='#10141c', fg=colour, justify='left',
                              anchor='w', font=('DejaVu Sans', size, weight))
            widget.pack(fill='x', padx=40, pady=8)
            return widget

        label(18, '#7fa7d9').configure(text=TITLE)
        self.headline = label(40, '#ffffff', 'bold')
        self.narration = label(24, '#d8dde6')
        self.footer = label(16, '#9aa4b2')

    def run(self, node: NarrationDisplay) -> None:
        def poll():
            if not rclpy.ok():
                self.root.destroy()
                return
            rclpy.spin_once(node, timeout_sec=0.0)
            if node.changed:
                node.changed = False
                width = max(self.root.winfo_width() - 80, 400)
                self.headline.configure(text=node.state.headline, wraplength=width)
                self.narration.configure(text=node.state.narration, wraplength=width)
                self.footer.configure(text='\n'.join(node.state.footer()), wraplength=width)
            self.root.after(100, poll)

        self.root.after(0, poll)
        self.root.mainloop()


def make_view(node: NarrationDisplay):
    """Pick the window when a display is available, else the terminal."""
    mode = node.get_parameter('mode').value
    has_display = bool(os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'))
    if mode == 'window' or (mode == 'auto' and has_display):
        try:
            return WindowView(node.get_parameter('fullscreen').value)
        except Exception as error:
            node.get_logger().warn(f'no window ({error}); using the terminal')
    return TerminalView()


def main(args=None):
    """Run the commentary screen."""
    rclpy.init(args=args)
    node = NarrationDisplay()
    try:
        make_view(node).run(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
