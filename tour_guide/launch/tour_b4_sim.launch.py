"""
Tour nodes for the simulated REPF B4, with the real B4 stops and dock pose.

Start after b4_sim.launch.py and Nav2 (see b4_sim.launch.py). Same nodes as
tour_sim.launch.py, preset with the demo battery rates, so a full B4 tour fits in one
charge, and with the commentary screen on:
    ros2 launch tour_guide tour_b4_sim.launch.py [sim_battery_start:=0.5]
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    tour_guide = get_package_share_directory('tour_guide')
    config = os.path.join(tour_guide, 'config')
    stops = os.path.join(get_package_share_directory('tour_guide_shared'), 'config', 'stops.yaml')

    return LaunchDescription([
        DeclareLaunchArgument(
            'sim_battery_start', default_value='1.0',
            description='simulated starting charge, 0.0 to 1.0 (0.5 shows a shortened tour)'),
        DeclareLaunchArgument(
            'sim_drain_per_meter', default_value='0.006',
            description='simulated drain per meter; above 0.006 drains faster than predicted'),
        DeclareLaunchArgument(
            'use_display', default_value='true', description='open the commentary screen'),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource([os.path.join(tour_guide, 'launch',
                                                        'tour_sim.launch.py')]),
            launch_arguments=[
                ('params_file', os.path.join(config, 'executive_b4_sim.yaml')),
                ('stops_file', stops),
                ('energy_rates_file', os.path.join(config, 'energy_rates_demo.yaml')),
                ('sim_battery_start', LaunchConfiguration('sim_battery_start')),
                ('sim_drain_per_meter', LaunchConfiguration('sim_drain_per_meter')),
                ('sim_drain_per_second', '0.001'),
                ('use_display', LaunchConfiguration('use_display')),
            ]),
    ])
