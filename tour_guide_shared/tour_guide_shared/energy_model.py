"""Serve battery-use estimates and record battery/odometry telemetry."""

import csv
import math
from pathlib import Path
from uuid import uuid4

from ament_index_python.packages import get_package_share_directory
from nav_msgs.msg import Odometry
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import BatteryState
from tour_guide_interfaces.srv import EstimateCost

from tour_guide_shared.energy_model_core import load_rates

_MAX_ODOM_STEP_M = 1.0


class EnergyModel(Node):
    """Estimate leg energy use and write samples for later model fitting."""

    def __init__(self):
        super().__init__('energy_model')
        default_rates_file = str(
            Path(get_package_share_directory('tour_guide_shared'))
            / 'config' / 'energy_rates.yaml')
        default_telemetry_file = str(
            Path.home() / '.ros' / 'tour_guide' / 'energy_samples.csv')
        self.declare_parameter('rates_file', default_rates_file)
        self.declare_parameter('telemetry_file', default_telemetry_file)
        self.declare_parameter('battery_topic', '/battery_state')
        self.declare_parameter('odom_topic', '/odom')

        rates_file = self.get_parameter('rates_file').value
        try:
            self.rates = load_rates(rates_file)
        except ValueError as exc:
            self.get_logger().fatal(str(exc))
            raise

        telemetry_file = Path(
            self.get_parameter('telemetry_file').value).expanduser()
        try:
            telemetry_file.parent.mkdir(parents=True, exist_ok=True)
            self._telemetry_stream = telemetry_file.open(
                'a', newline='', encoding='utf-8')
        except OSError as exc:
            self.get_logger().fatal(
                f'Could not open telemetry file "{telemetry_file}": {exc}')
            raise

        self._telemetry_writer = csv.writer(self._telemetry_stream)
        self._session_id = uuid4().hex
        if telemetry_file.stat().st_size == 0:
            self._telemetry_writer.writerow([
                'session_id', 'timestamp_s', 'battery_pct',
                'cumulative_distance_m'])
            self._telemetry_stream.flush()

        self._battery_pct = None
        self._last_position = None
        self._cumulative_distance_m = 0.0
        self._have_odom = False

        self.create_service(
            EstimateCost, '/estimate_cost', self._on_estimate_cost)
        self.create_subscription(
            BatteryState, self.get_parameter('battery_topic').value,
            self._on_battery, qos_profile_sensor_data)
        self.create_subscription(
            Odometry, self.get_parameter('odom_topic').value,
            self._on_odometry, qos_profile_sensor_data)
        self.create_timer(1.0, self._record_sample)

        self.get_logger().info(
            'Energy rates loaded: '
            f'alpha={self.rates.alpha_pct_per_m:g} percentage points/m, '
            f'beta={self.rates.beta_pct_per_s:g} percentage points/s.')
        self.get_logger().info(
            f'Logging battery and odometry samples to "{telemetry_file}".')

    def _on_estimate_cost(self, request, response):
        try:
            response.battery_pct = self.rates.estimate_cost(
                request.distance_m, request.duration_s)
        except ValueError as exc:
            self.get_logger().error(f'Rejected estimate request: {exc}')
            response.battery_pct = math.nan
        return response

    def _on_battery(self, message):
        percentage = message.percentage
        if not math.isfinite(percentage) or not 0.0 <= percentage <= 1.0:
            self.get_logger().warning(
                f'Ignoring invalid battery percentage: {percentage}.')
            return
        self._battery_pct = percentage * 100.0

    def _on_odometry(self, message):
        position = message.pose.pose.position
        current = (position.x, position.y)
        if not all(math.isfinite(value) for value in current):
            self.get_logger().warning('Ignoring non-finite odometry position.')
            return

        if self._last_position is not None:
            step_m = math.hypot(
                current[0] - self._last_position[0],
                current[1] - self._last_position[1])
            if step_m <= _MAX_ODOM_STEP_M:
                self._cumulative_distance_m += step_m

        self._last_position = current
        self._have_odom = True

    def _record_sample(self):
        if self._battery_pct is None or not self._have_odom:
            return

        timestamp_s = self.get_clock().now().nanoseconds / 1e9
        self._telemetry_writer.writerow([
            self._session_id,
            f'{timestamp_s:.3f}',
            f'{self._battery_pct:.3f}',
            f'{self._cumulative_distance_m:.3f}',
        ])
        self._telemetry_stream.flush()

    def destroy_node(self):
        """Close the telemetry file before destroying the ROS node."""
        if not self._telemetry_stream.closed:
            self._telemetry_stream.close()
        return super().destroy_node()


def main(args=None):
    """Run the energy-model node."""
    rclpy.init(args=args)
    node = None
    try:
        node = EnergyModel()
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
