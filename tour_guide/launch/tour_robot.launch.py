"""
Run a tour on the real TurtleBot 4 in REPF B4.

Start localization on the B4 map and Nav2 first, then:
    ros2 launch tour_guide tour_robot.launch.py [use_sim_battery:=true] [use_display:=false]
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node, SetParameter
from launch_ros.parameter_descriptions import ParameterValue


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
        DeclareLaunchArgument(
            'sim_drain_per_meter', default_value='0.006',
            description='demo battery drain per meter (fraction); matches energy_rates_demo.yaml'),
        DeclareLaunchArgument(
            'sim_drain_per_second', default_value='0.001',
            description='demo battery drain per second (fraction)'),
        DeclareLaunchArgument(
            'energy_rates_file',
            default_value=os.path.join(config_dir, 'energy_rates_demo.yaml'),
            description='alpha/beta the energy model predicts with (demo rates by default)'),
        DeclareLaunchArgument(
            'use_display', default_value='true',
            description='open the commentary screen (narration_display) on this computer'),
        DeclareLaunchArgument(
            'display_fullscreen', default_value='false',
            description='show the commentary screen full screen (Esc leaves full screen)'),
        DeclareLaunchArgument(
            'use_sim_time', default_value='false',
            description="use Gazebo's clock (rehearsal against b4_sim.launch.py only)"),
        SetParameter(name='use_sim_time', value=LaunchConfiguration('use_sim_time')),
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
                'drain_per_meter': ParameterValue(
                    LaunchConfiguration('sim_drain_per_meter'), value_type=float),
                'drain_per_second': ParameterValue(
                    LaunchConfiguration('sim_drain_per_second'), value_type=float),
            }],
        ),
        Node(
            package='tour_guide_shared',
            executable='energy_model',
            name='energy_model',
            output='screen',
            parameters=[{
                'battery_topic': '/battery_state',
                'rates_file': LaunchConfiguration('energy_rates_file'),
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
        Node(
            package='tour_guide',
            executable='narration_display',
            name='narration_display',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_display')),
            parameters=[{
                # show the simulated charge when the demo uses it
                'battery_topic': PythonExpression([
                    "'/sim_battery_state' if '", LaunchConfiguration('use_sim_battery'),
                    "' == 'true' else '/battery_state'"]),
                'fullscreen': ParameterValue(
                    LaunchConfiguration('display_fullscreen'), value_type=bool),
            }],
        ),
    ])
