import math

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String


class ObstacleDetector(Node):

    def __init__(self):
        super().__init__('obstacle_detector')

        # Configurable parameters
        self.declare_parameter('obstacle_threshold', 1.0)
        self.declare_parameter('front_angle_deg', 30.0)

        self.threshold = float(
            self.get_parameter('obstacle_threshold').value
        )

        self.front_angle = math.radians(
            float(self.get_parameter('front_angle_deg').value)
        )

        if self.threshold <= 0:
            raise ValueError('obstacle_threshold must be positive')

        if not 0 < self.front_angle <= math.pi:
            raise ValueError('front_angle_deg must be between 0 and 180')

        # Track previous status
        self.previous_status = None

        # Subscribe to LiDAR
        self.subscription = self.create_subscription(
            LaserScan,
            '/scan',
            self.scan_callback,
            10
        )

        # Publish obstacle status
        self.publisher = self.create_publisher(
            String,
            '/obstacle_status',
            10
        )

        self.get_logger().info(
            'Improved Vayuputra Obstacle Detector Started'
        )

        self.get_logger().info(
            f'Threshold: {self.threshold:.2f} m | '
            f'Front angle: +/-{math.degrees(self.front_angle):.1f} degrees'
        )

    def scan_callback(self, msg):

        nearest_distance = float('inf')

        for index, distance in enumerate(msg.ranges):

            angle = msg.angle_min + index * msg.angle_increment

            # Analyse only the front region
            if -self.front_angle <= angle <= self.front_angle:

                # Ignore invalid or out-of-range readings
                if (
                    math.isfinite(distance)
                    and msg.range_min <= distance <= msg.range_max
                ):
                    nearest_distance = min(
                        nearest_distance,
                        distance
                    )

        # Classify the path
        if not math.isfinite(nearest_distance):
            status = 'UNKNOWN'
            message = 'UNKNOWN | No valid front LiDAR readings'

        elif nearest_distance < self.threshold:
            status = 'BLOCKED'
            message = (
                f'BLOCKED | Nearest obstacle: '
                f'{nearest_distance:.2f} m'
            )

        else:
            status = 'CLEAR'
            message = (
                f'CLEAR | Nearest obstacle: '
                f'{nearest_distance:.2f} m'
            )

        # Publish only when the status changes
        if status != self.previous_status:

            result = String()
            result.data = message

            self.publisher.publish(result)

            self.get_logger().info(message)

            self.previous_status = status


def main(args=None):

    rclpy.init(args=args)

    node = ObstacleDetector()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
