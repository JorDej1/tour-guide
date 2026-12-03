"""Publish the configured tour stops for other ROS nodes."""

from pathlib import Path

import rclpy
from ament_index_python.packages import get_package_share_directory
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from tour_guide_interfaces.msg import Stop, StopArray

from tour_guide_shared.stop_manager_config import load_stops


class StopManager(Node):
    """Load stops from YAML and publish the complete stop list."""

    def __init__(self):
        super().__init__('stop_manager')
        default_file = str(
            Path(get_package_share_directory('tour_guide_shared')) /
            'config' / 'stops.yaml')
        self.declare_parameter('stops_file', default_file)

        stops_file = self.get_parameter('stops_file').value
        try:
            stops = load_stops(stops_file)
        except ValueError as exc:
            self.get_logger().fatal(str(exc))
            raise

        qos = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.publisher = self.create_publisher(StopArray, '/tour/stops', qos)

        message = StopArray()
        message.stops = [self._to_message(stop) for stop in stops]
        self.publisher.publish(message)
        self.get_logger().info(
            f'Published {len(stops)} tour stops from "{stops_file}".')

    @staticmethod
    def _to_message(stop):
        message = Stop()
        message.name = stop['name']
        message.x = float(stop['x'])
        message.y = float(stop['y'])
        message.yaw = float(stop['yaw'])
        message.priority = stop['priority']
        message.stop_time_seconds = float(stop['stop_time_seconds'])
        message.narration = stop['narration']
        message.order = stop['order']
        message.tag_id = stop['tag_id']
        return message


def main(args=None):
    """Run the stop manager node."""
    rclpy.init(args=args)
    node = StopManager()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
