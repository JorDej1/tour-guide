"""
Simulate REPF B4 in Gazebo, with localization on the real B4 map.

The world is built from the B4 map and the TurtleBot 4 starts on its dock, so the stops
and the dock pose are the same as in the live demo. Same role as turtlebot4_gz.launch.py
with localization:=true. Run, each in its own terminal:
    ros2 launch tour_guide b4_sim.launch.py
    ros2 launch turtlebot4_navigation nav2.launch.py use_sim_time:=true
    ros2 launch tour_guide tour_b4_sim.launch.py
With localization:=false it stands in for the robot alone, for rehearsing run_robot_tour.sh.
The world (worlds/repf_b4.sdf) is generated from the map by scripts/make_world_from_map.py.
"""

import math
import os
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, IncludeLaunchDescription,
                            SetEnvironmentVariable, SetLaunchConfiguration)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node

WORLD = 'repf_b4'
DOCK_X, DOCK_Y, DOCK_YAW_DEG = -6.39, -2.614, 23.6  # executive_robot.yaml's dock pose


def generate_launch_description():
    share = get_package_share_directory
    tour_guide = share('tour_guide')
    tb4_gz = share('turtlebot4_gz_bringup')
    create_gz = share('irobot_create_gz_bringup')

    resource_path = ':'.join([
        os.path.join(tour_guide, 'worlds'),
        os.path.join(tb4_gz, 'worlds'),
        os.path.join(create_gz, 'worlds'),
        str(Path(share('turtlebot4_description')).parent.resolve()),
        str(Path(share('irobot_create_description')).parent.resolve()),
    ])
    gui_plugin_path = ':'.join([
        os.path.join(share('turtlebot4_gz_gui_plugins'), 'lib'),
        os.path.join(share('irobot_create_gz_plugins'), 'lib'),
    ])

    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [os.path.join(share('ros_gz_sim'), 'launch', 'gz_sim.launch.py')]),
        launch_arguments=[('gz_args', [
            os.path.join(tour_guide, 'worlds', WORLD + '.sdf'), ' -r', ' -v 4',
            ' --gui-config ',
            PathJoinSubstitution([tb4_gz, 'gui', LaunchConfiguration('model'), 'gui.config'])])],
    )

    robot = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [os.path.join(tb4_gz, 'launch', 'turtlebot4_spawn.launch.py')]),
        launch_arguments=[
            ('namespace', ''),
            ('rviz', LaunchConfiguration('rviz')),
            ('localization', LaunchConfiguration('localization')),
            ('model', LaunchConfiguration('model')),
            ('x', str(DOCK_X)), ('y', str(DOCK_Y)), ('z', '0.0'),
            ('yaw', str(math.radians(DOCK_YAW_DEG)))],
    )

    return LaunchDescription([
        DeclareLaunchArgument('rviz', default_value='false', description='open RViz'),
        DeclareLaunchArgument('localization', default_value='true',
                              description='run localization on the B4 map'),
        DeclareLaunchArgument('model', default_value='standard',
                              choices=['standard', 'lite'], description='TurtleBot 4 model'),
        # The TurtleBot 4 bridges read these launch configurations further down.
        SetLaunchConfiguration('world', WORLD),
        SetLaunchConfiguration('use_sim_time', 'true'),
        SetLaunchConfiguration('map', os.path.join(tour_guide, 'maps', 'REPF_B4.yaml')),
        SetEnvironmentVariable('GZ_SIM_RESOURCE_PATH', resource_path),
        SetEnvironmentVariable('GZ_GUI_PLUGIN_PATH', gui_plugin_path),
        gazebo,
        Node(package='ros_gz_bridge', executable='parameter_bridge', name='clock_bridge',
             output='screen', arguments=['/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock']),
        robot,
    ])
