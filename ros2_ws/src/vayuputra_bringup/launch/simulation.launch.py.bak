import os

from launch import LaunchDescription
from launch.actions import ExecuteProcess, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory


def generate_launch_description():

    # Project paths
    home = os.path.expanduser('~')
    px4_dir = os.path.join(home, 'PX4-Autopilot')

    ros2_px4_install = os.path.join(
        home, 'ros2_px4_ws', 'install'
    )

    agent_path = os.path.join(
        ros2_px4_install,
        'microxrcedds_agent',
        'bin',
        'MicroXRCEAgent'
    )

    agent_lib = os.path.join(
        ros2_px4_install,
        'microxrcedds_agent',
        'lib'
    )

    # SLAM configuration
    slam_params = os.path.join(
        home,
        'vayuputra-airmouse',
        'config',
        'slam_params.yaml'
    )

    # Existing TF bringup
    bringup_dir = get_package_share_directory(
        'vayuputra_bringup'
    )

    tf_launch = os.path.join(
        bringup_dir,
        'launch',
        'bringup.launch.py'
    )

    # 1. PX4 SITL + Gazebo
    px4 = ExecuteProcess(
        cmd=['make', 'px4_sitl', 'gz_x500_lidar_2d'],
        cwd=px4_dir,
        additional_env={
            'PX4_GZ_WORLD': 'airmouse_map'
        },
        output='screen'
    )

    # 2. Micro XRCE-DDS Agent
    agent = ExecuteProcess(
        cmd=[agent_path, 'udp4', '-p', '8888'],
        additional_env={
            'LD_LIBRARY_PATH': (
                agent_lib + ':' +
                os.environ.get('LD_LIBRARY_PATH', '')
            )
        },
        output='screen'
    )

    # 3. Gazebo clock bridge
    clock_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        name='clock_bridge',
        arguments=[
            '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock'
        ],
        output='screen'
    )

    # 4. LiDAR bridge
    lidar_topic = (
        '/world/airmouse_map/model/x500_lidar_2d_0/'
        'link/link/sensor/lidar_2d_v2/scan'
    )

    lidar_bridge = Node(
        package='ros_gz_bridge',
        executable='parameter_bridge',
        name='lidar_bridge',
        arguments=[
            lidar_topic +
            '@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan'
        ],
        remappings=[
            (lidar_topic, '/scan')
        ],
        output='screen'
    )

    # 5. Odometry converter
    odometry = Node(
        package='vayuputra_mavlink',
        executable='odometry_converter',
        parameters=[{'use_sim_time': True}],
        output='screen'
    )

    # 6. IMU converter
    imu = Node(
        package='vayuputra_mavlink',
        executable='imu_converter',
        parameters=[{'use_sim_time': True}],
        output='screen'
    )

    # 7. Static TF and bringup
    tf_bringup = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(tf_launch)
    )

    # 8. SLAM Toolbox
    slam_dir = get_package_share_directory('slam_toolbox')

    slam_launch = os.path.join(
        slam_dir,
        'launch',
        'online_async_launch.py'
    )

    slam = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(slam_launch),
        launch_arguments={
            'slam_params_file': slam_params,
            'use_sim_time': 'true'
        }.items()
    )

    # 9. Obstacle detector
    obstacle_detector = Node(
        package='vayuputra_navigation',
        executable='obstacle_detector',
        output='screen'
    )

    # 10. Obstacle avoidance decision node
    obstacle_avoidance = Node(
        package='vayuputra_navigation',
        executable='obstacle_avoidance',
        output='screen'
    )

    # 11. RViz
    rviz = Node(
        package='rviz2',
        executable='rviz2',
        parameters=[
            {'use_sim_time': True}
        ],
        output='screen'
    )

    return LaunchDescription([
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
        rviz
    ])
