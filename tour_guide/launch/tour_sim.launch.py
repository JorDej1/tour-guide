"""
Run a tour in the TurtleBot 4 Gazebo simulation.

Terminal 1, simulation and localization:
    ros2 launch turtlebot4_gz_bringup turtlebot4_gz.launch.py \
        nav2:=false slam:=false localization:=true rviz:=true
Terminal 2, Nav2 (once the simulation has finished starting up):
    ros2 launch turtlebot4_navigation nav2.launch.py use_sim_time:=true
Terminal 3, stop_manager + tour_executive:
    ros2 launch tour_guide tour_sim.launch.py [stops_file:=...]
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    config_dir = os.path.join(get_package_share_directory('tour_guide'), 'config')
    stops_file = LaunchConfiguration('stops_file')

    return LaunchDescription([
        DeclareLaunchArgument(
            'params_file', default_value=os.path.join(config_dir, 'executive_sim.yaml'),
            description='tour_executive parameter file'),
        DeclareLaunchArgument(
            'stops_file', default_value=os.path.join(config_dir, 'stops_sim.yaml'),
            description='tour stops (stop_manager publishes them; the executive falls '
                        'back to reading the file if stop_manager is not running)'),
        DeclareLaunchArgument(
            'use_stop_manager', default_value='true',
            description='start stop_manager to publish the stops on /tour/stops'),
        Node(
            package='tour_guide_shared',
            executable='stop_manager',
            name='stop_manager',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_stop_manager')),
            parameters=[{'stops_file': stops_file, 'use_sim_time': True}],
        ),
        Node(
            package='tour_guide_shared',
            executable='sim_battery',
            name='sim_battery',
            output='screen',
            parameters=[{'use_sim_time': True}],
        ),
        Node(
            package='tour_guide_shared',
            executable='energy_model',
            name='energy_model',
            output='screen',
            parameters=[{
                'use_sim_time': True,
                'battery_topic': '/sim_battery_state',
            }],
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
            parameters=[LaunchConfiguration('params_file'), {'stops_file': stops_file}],
        ),
    ])