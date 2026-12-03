import rclpy

from rclpy.node import Node
from std_msgs.msg import String


class ObstacleAvoidanceNode(Node):

    def __init__(self):
        super().__init__('obstacle_avoidance_node')

        self.subscription = self.create_subscription(
            String,
            '/obstacle_status',
            self.obstacle_callback,
            10
        )

        self.publisher = self.create_publisher(
            String,
            '/avoidance_status',
            10
        )

        self.previous_decision = None

        self.get_logger().info(
            'Vayuputra Obstacle Avoidance Node Started'
        )

    def obstacle_callback(self, msg):

        status = msg.data.split('|')[0].strip()

        if status == 'CLEAR':
            decision = 'NAVIGATION_ALLOWED'

        elif status in ['BLOCKED', 'UNKNOWN']:
            decision = 'HOLD_REQUESTED'

        else:
            decision = 'HOLD_REQUESTED'

        if decision != self.previous_decision:

            result = String()
            result.data = decision

            self.publisher.publish(result)

            self.get_logger().info(
                f'Obstacle: {status} | Decision: {decision}'
            )

            self.previous_decision = decision


def main(args=None):

    rclpy.init(args=args)

    node = ObstacleAvoidanceNode()

    try:
        rclpy.spin(node)

    except KeyboardInterrupt:
        pass

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
