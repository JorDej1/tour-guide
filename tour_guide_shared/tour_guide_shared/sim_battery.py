"""Publish a simulated battery that drains with time and distance driven.

Gazebo does not drain the TurtleBot battery realistically, so this node
publishes its own sensor_msgs/BatteryState that the tour nodes can read
instead of the robot's /battery_state.
"""

import math

from irobot_create_msgs.msg import DockStatus
from nav_msgs.msg import Odometry
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import BatteryState
from std_srvs.srv import Trigger

from tour_guide_shared.sim_battery_model import BatteryModel

# Odometry jumps larger than this (for example after a simulation reset)
# are ignored instead of being counted as distance driven.
_MAX_STEP_M = 1.0


class SimBattery(Node):
    """Drain a fake battery from odometry and time, and publish it."""

    def __init__(self):
        super().__init__('sim_battery')
        self.declare_parameter('battery_topic', '/sim_battery_state')
        self.declare_parameter('odom_topic', '/odom')
        self.declare_parameter('dock_topic', '/dock_status')
        self.declare_parameter('start_percentage', 1.0)
        self.declare_parameter('drain_per_meter', 0.02)
        self.declare_parameter('drain_per_second', 0.001)
        self.declare_parameter('charge_per_second', 0.01)
        self.declare_parameter('publish_rate_hz', 1.0)

        self.model = BatteryModel(
            start_percentage=self._float_param('start_percentage'),
            drain_per_meter=self._float_param('drain_per_meter'),
            drain_per_second=self._float_param('drain_per_second'),
            charge_per_second=self._float_param('charge_per_second'))

        publish_rate_hz = self._float_param('publish_rate_hz')
        if publish_rate_hz <= 0:
            raise ValueError('publish_rate_hz must be greater than 0.')

        self._distance_since_update = 0.0
        self._last_position = None
        self._last_update_time = None
        self._docked = False
        self._last_logged_tenth = None

        battery_topic = self.get_parameter('battery_topic').value
        self.publisher = self.create_publisher(BatteryState, battery_topic, 10)
        self.create_subscription(
            Odometry, self.get_parameter('odom_topic').value,
            self._on_odom, qos_profile_sensor_data)
        self.create_subscription(
            DockStatus, self.get_parameter('dock_topic').value,
            self._on_dock_status, qos_profile_sensor_data)
        self.create_service(Trigger, '~/reset', self._on_reset)
        self.create_timer(1.0 / publish_rate_hz, self._on_timer)

        self.get_logger().info(
            f'Simulated battery publishing on "{battery_topic}", '
            f'starting at {self.model.percentage:.0%}.')

    def _float_param(self, name):
        return float(self.get_parameter(name).value)

    def _on_odom(self, message):
        position = message.pose.pose.position
        if self._last_position is not None:
            step = math.hypot(position.x - self._last_position[0],
                              position.y - self._last_position[1])
            if step <= _MAX_STEP_M:
                self._distance_since_update += step
        self._last_position = (position.x, position.y)

    def _on_dock_status(self, message):
        self._docked = message.is_docked

    def _on_timer(self):
        now = self.get_clock().now()
        if now.nanoseconds == 0:
            return  # Simulation clock has not started yet.
        if self._last_update_time is None:
            self._last_update_time = now
            self._publish(now)
            return

        elapsed_s = max(
            0.0, (now - self._last_update_time).nanoseconds / 1e9)
        self._last_update_time = now
        self.model.update(self._distance_since_update, elapsed_s, self._docked)
        self._distance_since_update = 0.0
        self._publish(now)

    def _publish(self, stamp):
        message = BatteryState()
        message.header.stamp = stamp.to_msg()
        message.percentage = self.model.percentage
        message.present = True
        # Fields this simulation does not model are NaN, per BatteryState.
        message.voltage = math.nan
        message.temperature = math.nan
        message.current = math.nan
        message.charge = math.nan
        message.capacity = math.nan
        message.design_capacity = math.nan
        message.power_supply_technology = (
            BatteryState.POWER_SUPPLY_TECHNOLOGY_LION)
        if self._docked:
            message.power_supply_status = (
                BatteryState.POWER_SUPPLY_STATUS_CHARGING)
        else:
            message.power_supply_status = (
                BatteryState.POWER_SUPPLY_STATUS_DISCHARGING)
        self.publisher.publish(message)
        self._log_every_ten_percent()

    def _log_every_ten_percent(self):
        tenth = int(self.model.percentage * 10)
        if tenth != self._last_logged_tenth:
            self._last_logged_tenth = tenth
            self.get_logger().info(
                f'Simulated battery at {self.model.percentage:.0%}.')

    def _on_reset(self, request, response):
        start_percentage = self._float_param('start_percentage')
        try:
            self.model.reset(start_percentage)
        except ValueError as exc:
            response.success = False
            response.message = str(exc)
            return response
        response.success = True
        response.message = f'Battery reset to {start_percentage:.0%}.'
        self.get_logger().info(response.message)
        return response


def main(args=None):
    """Run the simulated battery node."""
    rclpy.init(args=args)
    node = SimBattery()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()