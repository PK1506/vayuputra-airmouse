import rclpy
from rclpy.node import Node

from sensor_msgs.msg import LaserScan, Imu
from nav_msgs.msg import Odometry, OccupancyGrid


class SystemHealthMonitor(Node):

    def __init__(self):
        super().__init__('system_health_monitor')

        self.sensor_status = {
            'LiDAR': False,
            'Odometry': False,
            'IMU': False,
            'SLAM': False
        }

        self.create_subscription(
            LaserScan, '/scan',
            self.lidar_callback, 10)

        self.create_subscription(
            Odometry, '/odom',
            self.odom_callback, 10)

        self.create_subscription(
            Imu, '/sensors/imu/data',
            self.imu_callback, 10)

        self.create_subscription(
            OccupancyGrid, '/map',
            self.slam_callback, 10)

        self.create_timer(2.0, self.display_status)

        self.get_logger().info('Vayuputra System Health Monitor Started')

    def lidar_callback(self, msg):
        self.sensor_status['LiDAR'] = True

    def odom_callback(self, msg):
        self.sensor_status['Odometry'] = True

    def imu_callback(self, msg):
        self.sensor_status['IMU'] = True

    def slam_callback(self, msg):
        self.sensor_status['SLAM'] = True

    def display_status(self):

        print('\n===================================')
        print('     VAYUPUTRA SYSTEM MONITOR')
        print('===================================')

        for sensor, status in self.sensor_status.items():

            if status:
                print(f'{sensor:<12}: ONLINE')
            else:
                print(f'{sensor:<12}: WAITING')

        if all(self.sensor_status.values()):
            overall = 'ALL SYSTEMS ONLINE'
        else:
            overall = 'SYSTEM DEGRADED'

        print('-----------------------------------')
        print('Overall Status:', overall)
        print('===================================')


def main(args=None):

    rclpy.init(args=args)

    node = SystemHealthMonitor()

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
