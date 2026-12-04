"""Run a tour on the real TurtleBot 4 in REPF B4."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    config_dir = os.path.join(get_package_share_directory('tour_guide'), 'config')
    shared_config_dir = os.path.join(get_package_share_directory('tour_guide_shared'), 'config')
    stops_file = LaunchConfiguration('stops_file')

    return LaunchDescription([
        DeclareLaunchArgument(
            'params_file', default_value=os.path.join(config_dir, 'executive_robot.yaml'),
            description='tour_executive parameter file'),
        DeclareLaunchArgument(
            'stops_file', default_value=os.path.join(shared_config_dir, 'stops.yaml'),
            description='tour stops for B4'),
        DeclareLaunchArgument(
            'use_stop_manager', default_value='true',
            description='start stop_manager to publish the stops on /tour/stops'),
        Node(
            package='tour_guide_shared',
            executable='stop_manager',
            name='stop_manager',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_stop_manager')),
            parameters=[{'stops_file': stops_file}],
        ),
        Node(
            package='tour_guide',
            executable='tour_executive',
            name='tour_executive',
            output='screen',
            parameters=[LaunchConfiguration('params_file'), {'stops_file': stops_file}],
        ),
    ])
