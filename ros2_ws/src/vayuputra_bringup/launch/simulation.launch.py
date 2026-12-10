import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _launch_setup(context, *args, **kwargs):
    home = os.path.expanduser('~')
    px4_dir = os.path.join(home, 'PX4-Autopilot')
    ros2_px4_install = os.path.join(home, 'ros2_px4_ws', 'install')

    agent_path = os.path.join(
        ros2_px4_install, 'microxrcedds_agent', 'bin', 'MicroXRCEAgent'
    )
    agent_lib = os.path.join(
        ros2_px4_install, 'microxrcedds_agent', 'lib'
    )
    slam_params = os.path.join(
        home, 'vayuputra-airmouse', 'config', 'slam_params.yaml'
    )

    bringup_dir = get_package_share_directory('vayuputra_bringup')
    tf_launch = os.path.join(bringup_dir, 'launch', 'bringup.launch.py')

    nav_dir = get_package_share_directory('vayuputra_navigation')
    nav_config = os.path.join(nav_dir, 'config', 'navigation_topics.yaml')

    world = LaunchConfiguration('world').perform(context)
    headless = LaunchConfiguration('headless').perform(context).lower() == 'true'
    enable_rviz = LaunchConfiguration('rviz').perform(context).lower() == 'true'

    px4_env = {'PX4_GZ_WORLD': world}
    if world == 'maze_test':
        px4_env['PX4_GZ_MODEL_POSE'] = '-6.9,6.8,0.2,0,0,-1.5708'
    if headless:
        px4_env['HEADLESS'] = '1'

    # 1. PX4 SITL + Gazebo
    px4 = ExecuteProcess(
        cmd=['make', 'px4_sitl', 'gz_x500_lidar_2d'],
        cwd=px4_dir,
        additional_env=px4_env,
        output='screen',
    )

    # 2. Micro XRCE-DDS Agent
    agent = ExecuteProcess(
        cmd=[agent_path, 'udp4', '-p', '8888'],
        additional_env={
            'LD_LIBRARY_PATH': (
                agent_lib + ':' + os.environ.get('LD_LIBRARY_PATH', '')
            )
        },
        output='screen',
    )

    # 3. Gazebo clock bridge
    clock_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        name='clock_bridge',
        arguments=['/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock'],
        output='screen',
    )

    # 4. LiDAR bridge
    lidar_topic = (
        f'/world/{world}/model/x500_lidar_2d_0/'
        'link/link/sensor/lidar_2d_v2/scan'
    )
    lidar_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        name='lidar_bridge',
        arguments=[lidar_topic + '@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan'],
        remappings=[(lidar_topic, '/scan')],
        output='screen',
    )

    # 5. Odometry converter
    odometry = Node(
        package='vayuputra_mavlink',
        executable='odometry_converter',
        parameters=[{'use_sim_time': True}],
        output='screen',
    )

    # 6. IMU converter
    imu = Node(
        package='vayuputra_mavlink',
        executable='imu_converter',
        parameters=[{'use_sim_time': True}],
        output='screen',
    )

    # 7. Static TF and bringup
    tf_bringup = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(tf_launch)
    )

    # 8. SLAM Toolbox
    slam_dir = get_package_share_directory('slam_toolbox')
    slam_launch = os.path.join(slam_dir, 'launch', 'online_async_launch.py')
    slam = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(slam_launch),
        launch_arguments={
            'slam_params_file': slam_params,
            'use_sim_time': 'true',
        }.items(),
    )

    # 9. Obstacle detector
    obstacle_detector = Node(
        package='vayuputra_navigation',
        executable='obstacle_detector',
        output='screen',
    )

    # 10. Obstacle avoidance decision & local avoidance node
    obstacle_avoidance = Node(
        package='vayuputra_navigation',
        executable='obstacle_avoidance',
        output='screen',
    )

    # 11. Global planner & navigation interface node
    navigation_interface = Node(
        package='vayuputra_navigation',
        executable='navigation_interface_node',
        name='navigation_interface_node',
        parameters=[nav_config, {'use_sim_time': True}],
        output='screen',
    )

    # 12. PX4 autonomous flight controller
    flight_controller = Node(
        package='vayuputra_navigation',
        executable='autonomous_flight_controller',
        name='autonomous_flight_controller',
        output='screen',
    )

    actions = [
        px4,
        agent,
        clock_bridge,
        lidar_bridge,
        odometry,
        imu,
        tf_bringup,
        slam,
        obstacle_detector,
        obstacle_avoidance,
        navigation_interface,
        flight_controller,
    ]

    # 13. RViz
    if enable_rviz:
        rviz = Node(
            package='rviz2',
            executable='rviz2',
            parameters=[{'use_sim_time': True}],
            output='screen',
        )
        actions.append(rviz)

    return actions


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('world', default_value='airmouse_map'),
        DeclareLaunchArgument('headless', default_value='false'),
        DeclareLaunchArgument('rviz', default_value='true'),
        OpaqueFunction(function=_launch_setup),
    ])
