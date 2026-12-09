"""ROS 2 tour planner combining Nav2 paths and energy estimates."""

import math
from typing import List, Optional, Sequence, Tuple

from action_msgs.msg import GoalStatus
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from nav2_msgs.action import ComputePathToPose
from nav_msgs.msg import Path as NavPath
import rclpy
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import BatteryState
from tour_guide_interfaces.msg import Stop, StopArray
from tour_guide_interfaces.srv import EstimateCost, PlanTour

from tour_guide_shared.tour_planner_logic import LegCost, select_tour
from tour_guide_shared.tour_planner_utils import make_leg_cost, path_length


class TourPlanner(Node):
    """Serve battery/time-aware stop ordering using Nav2's configured planner."""

    def __init__(self):
        super().__init__('tour_planner')
        self._declare_parameters()

        self._stops: List[Stop] = []
        self._current_orientation = None
        self._map_frame = self.get_parameter('map_frame').value
        self._planner_id = self.get_parameter('planner_id').value
        self._nominal_speed_mps = float(
            self.get_parameter('nominal_speed_mps').value)
        self._dependency_wait_s = float(
            self.get_parameter('dependency_wait_s').value)
        self._max_stops = int(self.get_parameter('max_stops').value)
        self._dock_x = float(self.get_parameter('dock_x').value)
        self._dock_y = float(self.get_parameter('dock_y').value)
        self._dock_yaw = math.radians(
            float(self.get_parameter('dock_yaw_deg').value))
        self._dock_approach_offset_m = float(
            self.get_parameter('dock_approach_offset_m').value)

        if not math.isfinite(self._nominal_speed_mps) or self._nominal_speed_mps <= 0:
            raise ValueError('nominal_speed_mps must be finite and greater than zero.')
        if (not math.isfinite(self._dependency_wait_s)
                or self._dependency_wait_s <= 0):
            raise ValueError('dependency_wait_s must be finite and greater than zero.')
        if self._max_stops < 1:
            raise ValueError('max_stops must be at least one.')
        if (not all(math.isfinite(value) for value in (
                self._dock_x, self._dock_y, self._dock_yaw,
                self._dock_approach_offset_m))
                or self._dock_approach_offset_m < 0):
            raise ValueError('Dock pose and approach offset must be finite.')

        latched_qos = QoSProfile(
            depth=1,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            reliability=ReliabilityPolicy.RELIABLE)
        self.create_subscription(
            StopArray, self.get_parameter('stops_topic').value,
            self._on_stops, latched_qos)
        self.create_subscription(
            PoseWithCovarianceStamped, self.get_parameter('pose_topic').value,
            self._on_pose, 10)

        client_group = ReentrantCallbackGroup()
        self._path_client = ActionClient(
            self, ComputePathToPose,
            self.get_parameter('path_action').value,
            callback_group=client_group)
        self._cost_client = self.create_client(
            EstimateCost, self.get_parameter('estimate_cost_service').value,
            callback_group=client_group)
        self.create_service(
            PlanTour, self.get_parameter('plan_service').value,
            self._on_plan_tour)

        self.get_logger().info(
            f'Tour planner ready; path action is '
            f'"{self.get_parameter("path_action").value}", '
            f'planner_id="{self._planner_id}".')

    def _declare_parameters(self):
        defaults = {
            'stops_topic': '/tour/stops',
            'pose_topic': '/amcl_pose',
            'plan_service': '/tour_planner/plan_tour',
            'estimate_cost_service': '/estimate_cost',
            'path_action': '/compute_path_to_pose',
            'planner_id': 'GridBased',
            'map_frame': 'map',
            'nominal_speed_mps': 0.2,
            'dependency_wait_s': 5.0,
            'max_stops': 8,
            'dock_x': 0.0,
            'dock_y': 0.0,
            'dock_yaw_deg': 0.0,
            'dock_approach_offset_m': 0.6,
        }
        for name, value in defaults.items():
            self.declare_parameter(name, value)

    def _on_stops(self, message: StopArray):
        self._stops = list(message.stops)
        self.get_logger().info(f'Received {len(self._stops)} tour stops.')

    def _on_pose(self, message: PoseWithCovarianceStamped):
        self._current_orientation = message.pose.pose.orientation

    async def _on_plan_tour(self, request, response):
        """Build a cost matrix, select the route, and fill the service response."""
        try:
            # On a replan the executive leaves out the stops it has already done.
            excluded = set(request.exclude)
            stops = tuple(stop for stop in self._stops if stop.name not in excluded)
            if self._stops and not stops:
                response.success = True  # nothing left to visit: straight back to the dock
                response.ordered_stops = []
                response.skipped = []
                response.predicted_cost = 0.0
                return response
            self._validate_request(request, stops)
            await self._wait_for_dependencies()
            plan = await self._create_plan(request, stops)
        except (RuntimeError, ValueError, TimeoutError) as exc:
            self.get_logger().error(f'Could not create tour plan: {exc}')
            response.success = False
            response.ordered_stops = []
            response.skipped = []
            response.predicted_cost = math.nan
            return response

        response.success = True
        response.ordered_stops = [stops[index] for index in plan.ordered_indices]
        response.skipped = [stops[index].name for index in plan.skipped_indices]
        response.predicted_cost = plan.battery_pct
        self.get_logger().info(
            f'Planned {len(plan.ordered_indices)} stops, skipped '
            f'{len(plan.skipped_indices)}; predicted battery use '
            f'{plan.battery_pct:.2f} percentage points.')
        return response

    def _validate_request(self, request, stops: Sequence[Stop]):
        if not stops:
            raise ValueError('No stops have been received on /tour/stops.')
        if len(stops) > self._max_stops:
            raise ValueError(
                f'Received {len(stops)} stops; maximum supported is '
                f'{self._max_stops}.')
        names = [stop.name for stop in stops]
        if any(not name for name in names) or len(set(names)) != len(names):
            raise ValueError('Stop names must be non-empty and unique.')
        if any(
                not all(math.isfinite(value) for value in (
                    stop.x, stop.y, stop.yaw, stop.stop_time_seconds))
                or stop.stop_time_seconds < 0
                for stop in stops):
            raise ValueError(
                'Stop coordinates, yaw, and dwell times must be finite; '
                'dwell times must be non-negative.')
        if any(stop.order not in ('', 'first', 'last') for stop in stops):
            raise ValueError('Stop order must be "", "first", or "last".')
        if not all(math.isfinite(value) for value in (
                request.start_x, request.start_y,
                request.battery_pct, request.reserve_pct,
                request.time_budget_s)):
            raise ValueError('Plan request values must be finite.')
        if not 0.0 <= request.battery_pct <= 100.0:
            raise ValueError('battery_pct must be between 0 and 100.')
        if not 0.0 <= request.reserve_pct <= 100.0:
            raise ValueError('reserve_pct must be between 0 and 100.')
        if request.time_budget_s < 0:
            raise ValueError('time_budget_s must not be negative.')
        if request.budget_type not in ('none', 'battery', 'time'):
            raise ValueError(
                'budget_type must be "none", "battery", or "time".')

    async def _wait_for_dependencies(self):
        if not self._path_client.wait_for_server(
                timeout_sec=self._dependency_wait_s):
            raise RuntimeError(
                f'Nav2 path action "{self.get_parameter("path_action").value}" '
                'is unavailable.')
        if not self._cost_client.wait_for_service(
                timeout_sec=self._dependency_wait_s):
            raise RuntimeError(
                f'Energy service '
                f'"{self.get_parameter("estimate_cost_service").value}" '
                'is unavailable.')

    async def _create_plan(self, request, stops: Sequence[Stop]):
        start = self._make_pose(request.start_x, request.start_y, 0.0)
        if self._current_orientation is not None:
            start.pose.orientation = self._current_orientation

        dock_x = self._dock_x - self._dock_approach_offset_m * math.cos(
            self._dock_yaw)
        dock_y = self._dock_y - self._dock_approach_offset_m * math.sin(
            self._dock_yaw)
        dock = self._make_pose(dock_x, dock_y, self._dock_yaw)
        stop_poses = [
            self._make_pose(stop.x, stop.y, stop.yaw) for stop in stops]

        budget = self._budget(request)
        start_costs = [
            await self._leg_cost(
                start, stop_poses[index], stops[index].stop_time_seconds,
                request.budget_type)
            for index in range(len(stops))]
        return_costs = [
            await self._leg_cost(
                stop_poses[index], dock, 0.0, request.budget_type)
            for index in range(len(stops))]
        direct_return_cost = await self._leg_cost(
            start, dock, 0.0, request.budget_type)

        leg_costs = []
        for from_index, from_pose in enumerate(stop_poses):
            row = []
            for to_index, to_pose in enumerate(stop_poses):
                if from_index == to_index:
                    row.append(LegCost(0.0, 0.0))
                else:
                    row.append(await self._leg_cost(
                        from_pose, to_pose,
                        stops[to_index].stop_time_seconds,
                        request.budget_type))
            leg_costs.append(row)

        return select_tour(
            names=[stop.name for stop in stops],
            priorities=[stop.priority for stop in stops],
            order_hints=[stop.order for stop in stops],
            start_costs=start_costs,
            leg_costs=leg_costs,
            return_costs=return_costs,
            direct_return_cost=direct_return_cost,
            budget=budget)

    def _budget(self, request) -> Optional[float]:
        if request.budget_type == 'none':
            return None
        if request.budget_type == 'time':
            return request.time_budget_s
        return max(0.0, request.battery_pct - request.reserve_pct)

    async def _leg_cost(
            self, start: PoseStamped, goal: PoseStamped,
            destination_dwell_s: float, budget_type: str) -> LegCost:
        try:
            distance_m = await self._path_distance(start, goal)
        except RuntimeError as exc:
            # One leg Nav2 cannot plan (say, someone standing on a stop) should not sink
            # the whole tour: estimate it as a straight line with some detour.
            a, b = start.pose.position, goal.pose.position
            distance_m = 1.3 * math.hypot(b.x - a.x, b.y - a.y)
            self.get_logger().warning(f'{exc} Estimating that leg as {distance_m:.1f} m.')
        duration_s = distance_m / self._nominal_speed_mps + destination_dwell_s

        estimate_request = EstimateCost.Request(
            distance_m=distance_m, duration_s=duration_s)
        estimate = await self._cost_client.call_async(estimate_request)
        if (not math.isfinite(estimate.battery_pct)
                or estimate.battery_pct < 0):
            raise RuntimeError(
                'Energy model returned an invalid battery cost.')
        return make_leg_cost(
            budget_type, distance_m, duration_s, estimate.battery_pct)

    async def _path_distance(
            self, start: PoseStamped, goal: PoseStamped) -> float:
        action_goal = ComputePathToPose.Goal()
        action_goal.start = start
        action_goal.goal = goal
        action_goal.use_start = True
        action_goal.planner_id = self._planner_id

        goal_handle = await self._path_client.send_goal_async(action_goal)
        if not goal_handle.accepted:
            raise RuntimeError('Nav2 rejected a path-planning goal.')
        wrapped_result = await goal_handle.get_result_async()
        if wrapped_result.status != GoalStatus.STATUS_SUCCEEDED:
            raise RuntimeError(
                f'Nav2 path planning failed with status '
                f'{wrapped_result.status}.')

        path: NavPath = wrapped_result.result.path
        points = [
            (pose.pose.position.x, pose.pose.position.y)
            for pose in path.poses]
        return path_length(points)

    def _make_pose(self, x: float, y: float, yaw: float) -> PoseStamped:
        pose = PoseStamped()
        pose.header.frame_id = self._map_frame
        pose.header.stamp = self.get_clock().now().to_msg()
        pose.pose.position.x = float(x)
        pose.pose.position.y = float(y)
        pose.pose.orientation.z = math.sin(yaw / 2.0)
        pose.pose.orientation.w = math.cos(yaw / 2.0)
        return pose


def main(args=None):
    """Run the tour-planner service node."""
    rclpy.init(args=args)
    node = None
    try:
        node = TourPlanner()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
