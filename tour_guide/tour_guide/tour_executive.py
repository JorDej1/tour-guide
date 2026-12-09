"""Executive layer of the tour guide: runs one tour from undock to dock."""

import math
import time
from typing import Dict, List, Optional, Tuple

from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from nav2_simple_commander.robot_navigator import TaskResult
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.qos import DurabilityPolicy, qos_profile_sensor_data, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import BatteryState
from std_msgs.msg import String
from tour_guide.tour_logic import (
    Decision, conservative_battery_pct, fallback_order, load_stops_yaml,
    StopSpec, TourSequencer)
from tour_guide_interfaces.msg import Stop, StopArray
from tour_guide_interfaces.srv import PlanTour
from turtlebot4_navigation.turtlebot4_navigator import TurtleBot4Navigator


def spec_from_msg(msg: Stop) -> StopSpec:
    """Convert a Stop message into the plain StopSpec the logic module uses."""
    return StopSpec(name=msg.name, x=msg.x, y=msg.y, yaw=msg.yaw, priority=msg.priority,
                    stop_time_seconds=msg.stop_time_seconds, narration=msg.narration,
                    order=msg.order, tag_id=msg.tag_id)


def msg_from_spec(spec: StopSpec) -> Stop:
    """Convert a StopSpec back into a Stop message for publishing."""
    return Stop(name=spec.name, x=spec.x, y=spec.y, yaw=spec.yaw, priority=spec.priority,
                stop_time_seconds=spec.stop_time_seconds, narration=spec.narration,
                order=spec.order, tag_id=spec.tag_id)


class TourExecutive(TurtleBot4Navigator):
    """Runs a battery-aware tour: undock, visit planned stops, replan if needed, dock."""

    def __init__(self):
        super().__init__()
        self._declare_parameters()

        self._stop_specs: Dict[str, StopSpec] = {}
        self._stops_from_topic = False
        self._battery_pct: Optional[float] = None
        self._primary_battery_pct: Optional[float] = None
        self._sim_battery_pct: Optional[float] = None
        self._robot_xy: Optional[Tuple[float, float]] = None
        self._nav2_down = False
        self._sequencer = TourSequencer(
            reserve_pct=self._param('reserve_pct'),
            replan_margin_pct=self._param('replan_margin_pct'))

        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                             reliability=ReliabilityPolicy.RELIABLE)
        self.create_subscription(StopArray, '/tour/stops', self._on_stops, latched)
        # Sensor-data (best effort) QoS: the Create 3 publishes its battery best effort, and a
        # reliable subscription would never receive it. Best effort also hears reliable ones.
        self.create_subscription(BatteryState, self._param('battery_topic'),
                                 self._on_battery, qos_profile_sensor_data)
        if self._param('use_sim_battery'):
            self.create_subscription(
                BatteryState, self._param('sim_battery_topic'),
                self._on_sim_battery, qos_profile_sensor_data)
        self.create_subscription(PoseWithCovarianceStamped, 'amcl_pose', self._on_pose, 10)

        self._current_stop_pub = self.create_publisher(Stop, '/tour/current_stop', latched)
        # Keep the recent status messages, so a commentary screen that starts a moment late
        # still gets the plan.
        history = QoSProfile(depth=50, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                             reliability=ReliabilityPolicy.RELIABLE)
        self._status_pub = self.create_publisher(String, '/tour/status', history)
        self._plan_client = self.create_client(PlanTour, self._param('plan_service'))

    def _declare_parameters(self) -> None:
        defaults = {
            'stops_file': '',                 # used only if /tour/stops is silent
            'stops_wait_s': 5.0,
            'use_planner': True,
            'plan_service': '/tour_planner/plan_tour',
            'planner_wait_s': 5.0,
            'planner_call_timeout_s': 120.0,
            'budget_type': 'battery',         # 'none', 'battery' or 'time'
            'reserve_pct': 20.0,
            'time_budget_s': 0.0,
            'replan_margin_pct': 3.0,
            'battery_topic': '/battery_state',
            'use_sim_battery': False,
            'sim_battery_topic': '/sim_battery_state',
            'battery_wait_s': 15.0,           # the Create 3 publishes its battery about every 10 s
            'set_initial_pose': True,         # the tour starts with the robot on its dock
            'dock_x': 0.0,                    # robot pose when docked
            'dock_y': 0.0,
            'dock_yaw_deg': 0.0,
            'dock_approach_offset_m': 0.6,    # stop this far in front of the dock, then dock
            'nav_timeout_s': 180.0,
            'nav_retries': 1,
            'nav_recover_wait_s': 120.0,     # how long to wait for Nav2 to restart
        }
        for name, value in defaults.items():
            self.declare_parameter(name, value)

    def _param(self, name: str):
        return self.get_parameter(name).value

    def _on_stops(self, msg: StopArray) -> None:
        self._stop_specs = {stop.name: spec_from_msg(stop) for stop in msg.stops}
        self._stops_from_topic = True

    def _on_battery(self, msg: BatteryState) -> None:
        percentage = self._valid_battery_percentage(
            msg, self._param('battery_topic'))
        if percentage is not None:
            self._primary_battery_pct = percentage
            self._update_battery_pct()

    def _on_sim_battery(self, msg: BatteryState) -> None:
        percentage = self._valid_battery_percentage(
            msg, self._param('sim_battery_topic'))
        if percentage is not None:
            self._sim_battery_pct = percentage
            self._update_battery_pct()

    def _valid_battery_percentage(
            self, msg: BatteryState, topic: str) -> Optional[float]:
        percentage = msg.percentage
        if not math.isfinite(percentage) or not 0.0 <= percentage <= 1.0:
            self.get_logger().warning(
                f'Ignoring invalid battery percentage on {topic}: {percentage}.')
            return None
        return percentage * 100.0

    def _update_battery_pct(self) -> None:
        readings = [self._primary_battery_pct]
        if self._param('use_sim_battery'):
            readings.append(self._sim_battery_pct)
        self._battery_pct = conservative_battery_pct(*readings)

    def _on_pose(self, msg: PoseWithCovarianceStamped) -> None:
        self._robot_xy = (msg.pose.pose.position.x, msg.pose.pose.position.y)

    def run_tour(self) -> None:
        """Run one complete tour. Blocks until the robot is back on its dock."""
        if not self._load_stops():
            return

        if self._param('set_initial_pose'):
            self.setInitialPose(self._make_pose(*self._dock_pose()))
        self._report('waiting for Nav2')
        self.waitUntilNav2Active()

        if not self._wait_for_battery():
            return
        reserve = self._param('reserve_pct')
        if self._battery_pct is not None and self._battery_pct <= reserve:
            self._report(f'battery at {self._battery_pct:.0f} %, at or below the {reserve:.0f} % '
                         'reserve: not starting a tour')
            return
        # Plan from the dock approach pose: the map shows the dock itself as an obstacle,
        # and Nav2 cannot plan a path that starts inside one.
        plan, predicted, skipped = self._request_plan(start=self._approach_xy())
        self._sequencer.start(plan, predicted, self._battery_pct, skipped)
        self._report(f'tour plan: {" -> ".join(plan) or "(no stops)"}'
                     + (f', skipping {", ".join(skipped)}' if skipped else ''))

        if self.getDockedStatus():
            self._report('undocking')
            self.undock()

        while (name := self._sequencer.next_stop()) is not None:
            stop = self._stop_specs[name]
            if self._drive_to(stop.name, stop.x, stop.y, stop.yaw):
                self._present(stop)
                self._sequencer.mark_visited(name)
            else:
                self._sequencer.mark_failed(name)
                if self._nav2_down:
                    self._report('Nav2 is down: ending the tour where the robot is')
                    break
                self._report(f'could not reach {name}, skipping it')

            decision = self._sequencer.check_battery(self._battery_pct)
            if decision is Decision.RETURN_TO_DOCK:
                self._report(f'battery at {self._battery_pct:.0f} %, at or below the reserve: '
                             'ending the tour early')
                break
            if decision is Decision.REPLAN:
                self._replan()

        self._return_to_dock()
        summary = self._sequencer.summary()
        self._report('tour finished: ' + '; '.join(
            f'{key} {", ".join(names) or "none"}' for key, names in summary.items()))

    def _load_stops(self) -> bool:
        """Wait for stop_manager's list; fall back to the stops_file parameter."""
        deadline = time.monotonic() + self._param('stops_wait_s')
        while not self._stops_from_topic and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
        if self._stops_from_topic:
            self.get_logger().info(f'got {len(self._stop_specs)} stops from /tour/stops')
            return bool(self._stop_specs)

        path = self._param('stops_file')
        if not path:
            self.get_logger().error('no stops: /tour/stops is silent and stops_file is not set')
            return False
        try:
            stops = load_stops_yaml(path)
        except (OSError, ValueError) as error:
            self.get_logger().error(f'could not load stops_file: {error}')
            return False
        self._stop_specs = {stop.name: stop for stop in stops}
        self.get_logger().info(f'/tour/stops is silent; loaded {len(stops)} stops from {path}')
        return bool(stops)

    def _wait_for_battery(self) -> bool:
        """Wait for a first battery reading so the plan starts from a legit value."""
        deadline = time.monotonic() + self._param('battery_wait_s')
        while self._primary_battery_pct is None and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)
        while (self._param('use_sim_battery')
               and self._sim_battery_pct is None
               and time.monotonic() < deadline):
            rclpy.spin_once(self, timeout_sec=0.1)
        if self._primary_battery_pct is None:
            if self._param('use_sim_battery'):
                self.get_logger().error(
                    f'no real battery messages on {self._param("battery_topic")}; '
                    'refusing to start with simulated battery only')
                return False
            self.get_logger().warn(
                f'no messages on {self._param("battery_topic")}: '
                'battery checks are off')
            return True
        if self._param('use_sim_battery') and self._sim_battery_pct is None:
            self.get_logger().error(
                f'no simulated battery messages on '
                f'{self._param("sim_battery_topic")}; refusing to start tour')
            return False

        self._update_battery_pct()
        self._report(f'battery at {self._battery_pct:.0f} %')
        return True

    def _request_plan(self, start: Optional[Tuple[float, float]] = None
                      ) -> Tuple[List[str], Optional[float], List[str]]:
        """
        Ask tour_planner for an ordered plan; fall back to the file order.

        Returns (ordered stop names, predicted battery cost in percent, skipped
        names). The predicted cost is None when no planner answered, which
        turns off replanning (as of course there is nothing to replan with).
        """
        if self._param('use_planner') and self._plan_client.wait_for_service(
                timeout_sec=self._param('planner_wait_s')):
            start_x, start_y = start or self._robot_xy or self._approach_xy()
            request = PlanTour.Request(
                start_x=float(start_x), start_y=float(start_y),
                budget_type=self._param('budget_type'),
                battery_pct=float(self._battery_pct if self._battery_pct is not None else 100.0),
                reserve_pct=float(self._param('reserve_pct')),
                time_budget_s=float(self._param('time_budget_s')),
                exclude=self._sequencer.visited + self._sequencer.failed)
            future = self._plan_client.call_async(request)
            rclpy.spin_until_future_complete(
                self, future, timeout_sec=self._param('planner_call_timeout_s'))
            response = future.result()
            if response is not None and response.success:
                for stop in response.ordered_stops:
                    self._stop_specs.setdefault(stop.name, spec_from_msg(stop))
                return ([stop.name for stop in response.ordered_stops],
                        response.predicted_cost, list(response.skipped))
            self.get_logger().warn('tour_planner did not return a plan; using file order')
        elif self._param('use_planner'):
            service = self._param('plan_service')
            self.get_logger().warn(f'{service} not available; using file order')

        ordered = fallback_order(list(self._stop_specs.values()))
        return [stop.name for stop in ordered], None, []

    def _replan(self) -> None:
        expected = self._sequencer.expected_battery_pct()
        self._report(f'battery {self._battery_pct:.0f} % vs {expected:.0f} % predicted: '
                     'replanning')
        plan, predicted, skipped = self._request_plan()
        if predicted is None:
            self._report('no planner available; keeping the current plan')
            return
        self._sequencer.apply_replan(plan, predicted, self._battery_pct, skipped)
        self._report(f'new plan: {" -> ".join(self._sequencer.remaining) or "return to dock"}')

    def _drive_to(self, label: str, x: float, y: float, yaw: float) -> bool:
        """Drive to a pose with Nav2, retrying on failure. Returns True once it gets there."""
        pose = self._make_pose(x, y, yaw, stamp_now=False)
        attempts = 1 + int(self._param('nav_retries'))
        for attempt in range(1, attempts + 1):
            if attempt > 1:
                self._pause(5.0)  # give Nav2 a moment to settle
            self._report(f'driving to {label}'
                         + (f' (attempt {attempt}/{attempts})' if attempt > 1 else ''))
            if not self._send_goal(pose, label):
                return False
            # Robot time (sim time in Gazebo), so a slow simulation does not time out early.
            deadline = self._now_s() + self._param('nav_timeout_s')
            timed_out = False
            while not self.isTaskComplete():  # spins this node every 0.1 s
                if self._now_s() > deadline:
                    self.get_logger().warn(f'navigation to {label} timed out')
                    self.cancelTask()
                    timed_out = True
                    break
            # After a timeout getResult() still holds the previous goal's result.
            if not timed_out and self.getResult() == TaskResult.SUCCEEDED:
                return True
        return False

    def _send_goal(self, pose: PoseStamped, label: str) -> bool:
        """Send a goal, waiting out a Nav2 restart. Returns False if Nav2 stays down."""
        wait_s = self._param('nav_recover_wait_s')
        deadline = time.monotonic() + wait_s
        while not self.goToPose(pose):
            if time.monotonic() > deadline:
                self.get_logger().error(f'Nav2 kept rejecting the goal for {label}')
                self._nav2_down = True
                return False
            self.get_logger().warn(f'Nav2 rejected the goal for {label}; '
                                   'waiting for it to come back')
            self._pause(min(5.0, max(0.1, wait_s / 10.0)))
        return True

    def _present(self, stop: StopSpec) -> None:
        """Publish the stop for narration_display and hold it for its stop time."""
        self._current_stop_pub.publish(msg_from_spec(stop))
        self._report(f'at {stop.name}: {stop.narration}')
        end = self._now_s() + stop.stop_time_seconds
        while self._now_s() < end:
            rclpy.spin_once(self, timeout_sec=0.1)

    def _pause(self, seconds: float) -> None:
        """Wait in wall-clock time while still processing callbacks."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rclpy.spin_once(self, timeout_sec=0.1)

    def _now_s(self) -> float:
        """Return the node clock in seconds (sim time when use_sim_time is set)."""
        return self.get_clock().now().nanoseconds / 1e9

    def _return_to_dock(self) -> None:
        if self._nav2_down:
            self.get_logger().error('Nav2 is down: cannot drive back to the dock')
            return
        self._report('returning to dock')
        approach_x, approach_y = self._approach_xy()
        reached = self._drive_to('dock approach', approach_x, approach_y, self._dock_pose()[2])
        if not reached:
            self.get_logger().error('could not reach the dock approach pose; not docking')
            return
        self._report('docking')
        self.dock()
        if self.getDockedStatus():
            self._report('docked')
        else:
            self.get_logger().error('docking failed; the robot is NOT on its dock')

    # ---------------------------------------------------------------- helpers

    def _dock_pose(self) -> Tuple[float, float, float]:
        """Return the docked robot pose from parameters."""
        return (self._param('dock_x'), self._param('dock_y'),
                math.radians(self._param('dock_yaw_deg')))

    def _approach_xy(self) -> Tuple[float, float]:
        """Return where the robot lines up before docking: straight behind the docked pose."""
        dock_x, dock_y, dock_yaw = self._dock_pose()  # the docked robot faces the dock
        offset = self._param('dock_approach_offset_m')
        return (dock_x - offset * math.cos(dock_yaw), dock_y - offset * math.sin(dock_yaw))

    def _make_pose(self, x: float, y: float, yaw: float, stamp_now: bool = False) -> PoseStamped:
        """Build a map-frame pose; yaw in radians."""
        pose = PoseStamped()
        pose.header.frame_id = 'map'
        if stamp_now:
            pose.header.stamp = self.get_clock().now().to_msg()
        pose.pose.position.x = float(x)
        pose.pose.position.y = float(y)
        pose.pose.orientation.z = math.sin(yaw / 2.0)
        pose.pose.orientation.w = math.cos(yaw / 2.0)
        return pose

    def _report(self, text: str) -> None:
        self.get_logger().info(text)
        self._status_pub.publish(String(data=text))


def main(args=None):
    rclpy.init(args=args)
    executive = TourExecutive()
    try:
        executive.run_tour()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        executive.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
