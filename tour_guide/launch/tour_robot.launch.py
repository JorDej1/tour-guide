"""Run a tour on the real TurtleBot 4 in REPF B4."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.parameter_descriptions import ParameterValue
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
        DeclareLaunchArgument(
            'use_sim_battery', default_value='false',
            description='use an accelerated simulated charge for the demo, '
                        'while retaining the real battery as a safety floor'),
        DeclareLaunchArgument(
            'sim_battery_start_percentage', default_value='0.35',
            description='simulated starting charge as a fraction from 0.0 to 1.0'),
        Node(
            package='tour_guide_shared',
            executable='stop_manager',
            name='stop_manager',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_stop_manager')),
            parameters=[{'stops_file': stops_file}],
        ),
        Node(
            package='tour_guide_shared',
            executable='sim_battery',
            name='sim_battery',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_sim_battery')),
            parameters=[{
                'battery_topic': '/sim_battery_state',
                'start_percentage': ParameterValue(
                    LaunchConfiguration('sim_battery_start_percentage'),
                    value_type=float),
                'charge_per_second': 0.0,
            }],
        ),
        Node(
            package='tour_guide_shared',
            executable='energy_model',
            name='energy_model',
            output='screen',
            parameters=[{'battery_topic': '/battery_state'}],
        ),
        Node(
            package='tour_guide_shared',
            executable='tour_planner',
            name='tour_planner',
            output='screen',
            parameters=[LaunchConfiguration('params_file')],
        ),
        Node(
            package='tour_guide',
            executable='tour_executive',
            name='tour_executive',
            output='screen',
            parameters=[
                LaunchConfiguration('params_file'),
                {
                    'stops_file': stops_file,
                    'use_sim_battery': ParameterValue(
                        LaunchConfiguration('use_sim_battery'),
                        value_type=bool),
                },
            ],
        ),
    ])
