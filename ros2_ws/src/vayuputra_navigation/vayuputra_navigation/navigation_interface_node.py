import math
import threading
import time
from typing import List, Optional, Tuple

import rclpy
from geometry_msgs.msg import PoseStamped, Twist
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid, Odometry, Path
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import Bool, String
import tf2_ros

from vayuputra_navigation.global_planner import AStarPlanner


def _wrap_angle(angle: float) -> float:
    return math.atan2(math.sin(angle), math.cos(angle))


def _yaw_from_quaternion(q) -> float:
    siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
    cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
    return math.atan2(siny_cosp, cosy_cosp)


def _transform_xy(x: float, y: float, tf_msg) -> Tuple[float, float]:
    t = tf_msg.transform.translation
    yaw = _yaw_from_quaternion(tf_msg.transform.rotation)
    cy = math.cos(yaw)
    sy = math.sin(yaw)
    return (t.x + x * cy - y * sy, t.y + x * sy + y * cy)


class NavigationInterfaceNode(Node):
    """Coordinates goal intake, A* global planning on /map, and waypoint tracking."""

    def __init__(self):
        super().__init__('navigation_interface_node')

        parameters = {
            'goal_topic': '/navigation/goal',
            'goal_message_type': 'geometry_msgs/msg/PoseStamped',
            'cmd_vel_topic': '/navigation/cmd_vel',
            'cmd_vel_message_type': 'geometry_msgs/msg/Twist',
            'status_topic': '/navigation/status',
            'status_message_type': 'std_msgs/msg/String',
            'navigate_action': '/navigate_to',
            'navigate_action_type': 'nav2_msgs/action/NavigateToPose',
        }
        for name, default_value in parameters.items():
            self.declare_parameter(name, default_value)

        self.declare_parameter('robot_radius', 0.28)
        self.declare_parameter('soft_clearance_radius', 0.65)
        self.declare_parameter('waypoint_tolerance', 0.18)
        self.declare_parameter('goal_tolerance', 0.35)
        self.declare_parameter('max_speed', 0.50)
        self.declare_parameter('max_yaw_rate', 0.85)
        self.declare_parameter('yaw_gain', 1.4)
        self.declare_parameter('replan_interval_sec', 3.0)

        self.goal_topic = str(self.get_parameter('goal_topic').value)
        self.status_topic = str(self.get_parameter('status_topic').value)
        self.navigate_action = str(self.get_parameter('navigate_action').value)

        self.waypoint_tolerance = float(self.get_parameter('waypoint_tolerance').value)
        self.goal_tolerance = float(self.get_parameter('goal_tolerance').value)
        self.max_speed = float(self.get_parameter('max_speed').value)
        self.max_yaw_rate = float(self.get_parameter('max_yaw_rate').value)
        self.yaw_gain = float(self.get_parameter('yaw_gain').value)
        self.replan_interval_sec = float(self.get_parameter('replan_interval_sec').value)

        self.planner = AStarPlanner(
            occupied_threshold=50,
            robot_radius=float(self.get_parameter('robot_radius').value),
            soft_clearance_radius=float(self.get_parameter('soft_clearance_radius').value),
            unknown_cost=1.8,
            virtual_margin_m=4.0,
            max_waypoint_spacing=1.2,
            downsample_factor=2,
        )
        self.check_planner = AStarPlanner(
            occupied_threshold=50,
            robot_radius=float(self.get_parameter('robot_radius').value),
            soft_clearance_radius=float(self.get_parameter('soft_clearance_radius').value),
            unknown_cost=1.8,
            virtual_margin_m=4.0,
            max_waypoint_spacing=1.2,
            downsample_factor=2,
        )

        self.cb_group = ReentrantCallbackGroup()
        self.lock = threading.RLock()

        # TF2 for map <-> odom <-> base_link
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)

        # State
        self.latest_map: Optional[OccupancyGrid] = None
        self.latest_odom: Optional[Odometry] = None
        self.flight_state = 'INIT'
        self.avoidance_status = 'NAVIGATION_ALLOWED'
        self.hold_since: Optional[float] = None

        self.goal_xy: Optional[Tuple[float, float]] = None
        self.goal_frame = 'map'
        self.waypoints: List[Tuple[float, float]] = []
        self.wp_idx = 0
        self.nav_state = 'IDLE'
        self.last_published_nav_state: Optional[str] = None
        self.replan_needed = False
        self.plan_in_progress = False
        self.last_plan_wall = 0.0
        self.last_map_check_wall = 0.0
        self.consecutive_plan_failures = 0
        self.recoveries = 0
        self.mission_start_wall = 0.0

        # Subscribers
        self.create_subscription(
            PoseStamped,
            self.goal_topic,
            self.goal_callback,
            10,
            callback_group=self.cb_group,
        )
        self.create_subscription(
            OccupancyGrid,
            '/map',
            self.map_callback,
            10,
            callback_group=self.cb_group,
        )
        self.create_subscription(
            Odometry,
            '/odom',
            self.odom_callback,
            10,
            callback_group=self.cb_group,
        )
        self.create_subscription(
            String,
            '/avoidance_status',
            self.avoidance_callback,
            10,
            callback_group=self.cb_group,
        )
        self.create_subscription(
            String,
            '/navigation/flight_state',
            self.flight_state_callback,
            10,
            callback_group=self.cb_group,
        )

        # Publishers
        self.desired_cmd_pub = self.create_publisher(Twist, '/navigation/desired_cmd_vel', 10)
        self.status_pub = self.create_publisher(String, self.status_topic, 10)
        self.plan_pub = self.create_publisher(Path, '/navigation/plan', 10)
        self.mission_active_pub = self.create_publisher(Bool, '/navigation/mission_active', 10)

        # Action Server (/navigate_to)
        self._action_server = ActionServer(
            self,
            NavigateToPose,
            self.navigate_action,
            execute_callback=self.execute_navigate_action,
            goal_callback=self.action_goal_callback,
            cancel_callback=self.action_cancel_callback,
            callback_group=self.cb_group,
        )

        self.timer = self.create_timer(0.05, self.control_loop, callback_group=self.cb_group)
        self.mission_timer = self.create_timer(0.2, self.publish_mission_active, callback_group=self.cb_group)

        self.get_logger().info('Navigation interface configuration:')
        for name in parameters:
            self.get_logger().info(f'{name}: {self.get_parameter(name).value}')
        self.get_logger().info('Global A* planner and /navigate_to action server ready')

    def _publish_status(self, state: str):
        self.nav_state = state
        if state != self.last_published_nav_state:
            msg = String()
            msg.data = state
            self.status_pub.publish(msg)
            self.get_logger().info(f'Navigation status: {state}')
            self.last_published_nav_state = state

    def publish_mission_active(self):
        with self.lock:
            active = self.goal_xy is not None and self.nav_state not in (
                'IDLE',
                'GOAL_REACHED',
                'FAILED',
                'CANCELLED',
            )
        msg = Bool()
        msg.data = active
        self.mission_active_pub.publish(msg)

    def _get_robot_pose_map(self) -> Optional[Tuple[float, float, float]]:
        try:
            tf_msg = self.tf_buffer.lookup_transform('map', 'base_link', rclpy.time.Time())
            x = float(tf_msg.transform.translation.x)
            y = float(tf_msg.transform.translation.y)
            yaw = _yaw_from_quaternion(tf_msg.transform.rotation)
            return x, y, yaw
        except Exception:
            pass

        if self.latest_odom is not None:
            p = self.latest_odom.pose.pose.position
            q = self.latest_odom.pose.pose.orientation
            return float(p.x), float(p.y), _yaw_from_quaternion(q)
        return None

    def _accept_goal(self, pose_stamped: PoseStamped):
        gx = float(pose_stamped.pose.position.x)
        gy = float(pose_stamped.pose.position.y)
        frame = (pose_stamped.header.frame_id or 'map').strip()
        if frame == 'odom':
            try:
                tf_msg = self.tf_buffer.lookup_transform('map', 'odom', rclpy.time.Time())
                gx, gy = _transform_xy(gx, gy, tf_msg)
            except Exception:
                self.get_logger().warning('map->odom TF unavailable; treating odom goal directly in map')

        with self.lock:
            self.goal_xy = (gx, gy)
            self.goal_frame = 'map'
            self.waypoints = []
            self.wp_idx = 0
            self.replan_needed = True
            self.consecutive_plan_failures = 0
            self.recoveries = 0
            self.hold_since = None
            self.mission_start_wall = time.monotonic()
            self._publish_status('PLANNING')
            self.publish_mission_active()

        self.get_logger().info(f'Accepted navigation goal: ({gx:.2f}, {gy:.2f}) in map frame')

    def goal_callback(self, msg: PoseStamped):
        self._accept_goal(msg)

    def map_callback(self, msg: OccupancyGrid):
        with self.lock:
            self.latest_map = msg
            now = time.monotonic()
            if (
                self.goal_xy is not None
                and self.waypoints
                and self.wp_idx < len(self.waypoints)
                and (now - self.last_map_check_wall) >= 0.8
            ):
                self.last_map_check_wall = now
                remaining = self.waypoints[self.wp_idx:]
                if len(remaining) >= 2 and self.check_planner.is_path_blocked(msg, remaining):
                    self.get_logger().info('Map update blocked remaining path — triggering replan')
                    self.replan_needed = True

    def odom_callback(self, msg: Odometry):
        self.latest_odom = msg

    def flight_state_callback(self, msg: String):
        self.flight_state = msg.data.split('|')[0].strip()

    def avoidance_callback(self, msg: String):
        tag = msg.data.split('|')[0].strip()
        with self.lock:
            self.avoidance_status = tag
            now = time.monotonic()
            if tag == 'HOLD_REQUESTED':
                if self.hold_since is None:
                    self.hold_since = now
                elif (now - self.hold_since) >= 1.0 and self.goal_xy is not None:
                    self.replan_needed = True
                    self.recoveries += 1
                    self.hold_since = now
            else:
                self.hold_since = None

    def _publish_plan_msg(self, waypoints: List[Tuple[float, float]]):
        path = Path()
        path.header.stamp = self.get_clock().now().to_msg()
        path.header.frame_id = 'map'
        for x, y in waypoints:
            ps = PoseStamped()
            ps.header = path.header
            ps.pose.position.x = float(x)
            ps.pose.position.y = float(y)
            ps.pose.position.z = 1.0
            ps.pose.orientation.w = 1.0
            path.poses.append(ps)
        self.plan_pub.publish(path)

    def _run_async_plan(self, map_msg: OccupancyGrid, start_xy: Tuple[float, float], goal_xy: Tuple[float, float]):
        try:
            new_path = self.planner.plan(map_msg, start_xy, goal_xy)
        except Exception as exc:
            self.get_logger().error(f'Global planner error: {exc}')
            new_path = None

        now = time.monotonic()
        with self.lock:
            self.plan_in_progress = False
            self.last_plan_wall = now
            self.replan_needed = False
            if self.goal_xy != goal_xy:
                return
            pose = self._get_robot_pose_map()
            rx, ry = (pose[0], pose[1]) if pose is not None else start_xy

            if new_path and len(new_path) >= 2:
                self.waypoints = new_path
                self.wp_idx = 1
                while (
                    self.wp_idx < len(new_path) - 1
                    and math.hypot(new_path[self.wp_idx][0] - rx, new_path[self.wp_idx][1] - ry) < 0.45
                ):
                    self.wp_idx += 1
                self.consecutive_plan_failures = 0
                self._publish_plan_msg(new_path)
            elif new_path and len(new_path) == 1:
                self.waypoints = [(rx, ry), goal_xy]
                self.wp_idx = 1
                self.consecutive_plan_failures = 0
                self._publish_plan_msg(self.waypoints)
            else:
                self.consecutive_plan_failures += 1
                self.get_logger().warning(
                    f'Global planner found no path (attempt {self.consecutive_plan_failures})'
                )
                if self.consecutive_plan_failures >= 8:
                    self.desired_cmd_pub.publish(Twist())
                    self._publish_status('FAILED')
                    self.publish_mission_active()

    def control_loop(self):
        with self.lock:
            if self.goal_xy is None or self.nav_state in ('IDLE', 'GOAL_REACHED', 'FAILED', 'CANCELLED'):
                self.desired_cmd_pub.publish(Twist())
                return

            if self.flight_state == 'FAILSAFE':
                self.desired_cmd_pub.publish(Twist())
                self._publish_status('FAILED')
                return

            if self.flight_state == 'INVALID_DATA':
                self.desired_cmd_pub.publish(Twist())
                if self.nav_state in ('NAVIGATING', 'AVOIDING', 'BLOCKED', 'REPLANNING'):
                    self._publish_status('FAILED')
                else:
                    self._publish_status('TAKING_OFF')
                return

            pose = self._get_robot_pose_map()
            if pose is None:
                self.desired_cmd_pub.publish(Twist())
                return
            rx, ry, ryaw = pose
            gx, gy = self.goal_xy

            # Wait for flight controller takeoff before commanding lateral motion
            if self.flight_state not in ('READY', 'HOVERING'):
                self.desired_cmd_pub.publish(Twist())
                self._publish_status('TAKING_OFF')
                return

            dist_goal = math.hypot(gx - rx, gy - ry)
            if dist_goal <= self.goal_tolerance:
                self.desired_cmd_pub.publish(Twist())
                self._publish_status('GOAL_REACHED')
                self.publish_mission_active()
                return

            now = time.monotonic()
            need_plan = self.replan_needed or not self.waypoints

            if need_plan:
                if self.latest_map is not None:
                    if not self.plan_in_progress:
                        self.plan_in_progress = True
                        self._publish_status('REPLANNING' if self.waypoints else 'PLANNING')
                        map_snap = self.latest_map
                        goal_snap = (gx, gy)
                        threading.Thread(
                            target=self._run_async_plan,
                            args=(map_snap, (rx, ry), goal_snap),
                            daemon=True,
                        ).start()
                    if not self.waypoints:
                        self.desired_cmd_pub.publish(Twist())
                        return
                else:
                    # Wait briefly for SLAM /map, or use direct waypoint fallback after 2s
                    if (now - self.mission_start_wall) > 2.0 and not self.waypoints:
                        self.waypoints = [(rx, ry), (gx, gy)]
                        self.wp_idx = 1
                        self.replan_needed = False
                        self._publish_plan_msg(self.waypoints)
                    else:
                        self.desired_cmd_pub.publish(Twist())
                        return

            if not self.waypoints or self.wp_idx >= len(self.waypoints):
                self.desired_cmd_pub.publish(Twist())
                return

            # Advance along waypoints
            while self.wp_idx < len(self.waypoints) - 1:
                wx, wy = self.waypoints[self.wp_idx]
                d_wp = math.hypot(wx - rx, wy - ry)
                if d_wp <= self.waypoint_tolerance:
                    self.wp_idx += 1
                    continue
                nx, ny = self.waypoints[self.wp_idx + 1]
                d_next = math.hypot(nx - rx, ny - ry)
                if d_wp < 0.35 and d_next < d_wp and d_next < 0.9:
                    self.wp_idx += 1
                    continue
                break

            tx, ty = self.waypoints[self.wp_idx]
            dx = tx - rx
            dy = ty - ry
            dist_wp = math.hypot(dx, dy)
            target_yaw = math.atan2(dy, dx)
            yaw_err = _wrap_angle(target_yaw - ryaw)

            cmd = Twist()
            cmd.angular.z = max(-self.max_yaw_rate, min(self.max_yaw_rate, self.yaw_gain * yaw_err))

            speed = min(self.max_speed, 0.75 * dist_goal + 0.20)
            speed = max(0.20, speed)

            # Decelerate smoothly when approaching a sharp upcoming corner
            if self.wp_idx + 1 < len(self.waypoints) and dist_wp < 1.2 and dist_wp > 0.05:
                nx, ny = self.waypoints[self.wp_idx + 1]
                ndx, ndy = nx - tx, ny - ty
                if math.hypot(ndx, ndy) > 0.05:
                    turn_ang = abs(_wrap_angle(math.atan2(ndy, ndx) - target_yaw))
                    if turn_ang >= math.radians(40.0):
                        corner_cap = 0.20 + 0.14 * (dist_wp / 1.2)
                        speed = min(speed, corner_cap)

            if abs(yaw_err) > math.radians(38.0) and self.avoidance_status != 'AVOIDING':
                cmd.linear.x = 0.0
                cmd.linear.y = 0.0
            elif self.avoidance_status == 'AVOIDING' and abs(yaw_err) <= math.radians(105.0):
                # Keep desired travel vector alive in body frame while local avoidance steers around obstacles
                cmd.linear.x = speed * math.cos(yaw_err)
                cmd.linear.y = speed * math.sin(yaw_err)
            elif abs(yaw_err) <= math.radians(105.0):
                cmd.linear.x = speed * max(0.25, math.cos(yaw_err))
                if abs(yaw_err) < math.radians(35.0):
                    cmd.linear.y = 0.30 * speed * math.sin(yaw_err)

            self.desired_cmd_pub.publish(cmd)
            if self.avoidance_status == 'AVOIDING':
                self._publish_status('AVOIDING')
            elif self.avoidance_status == 'HOLD_REQUESTED':
                self._publish_status('BLOCKED')
            else:
                self._publish_status('NAVIGATING')

    def action_goal_callback(self, goal_request):
        return GoalResponse.ACCEPT

    def action_cancel_callback(self, goal_handle):
        return CancelResponse.ACCEPT

    def execute_navigate_action(self, goal_handle):
        self._accept_goal(goal_handle.request.pose)
        feedback = NavigateToPose.Feedback()
        result = NavigateToPose.Result()
        start_time = time.monotonic()

        while rclpy.ok():
            if goal_handle.is_cancel_requested:
                with self.lock:
                    self.goal_xy = None
                    self._publish_status('CANCELLED')
                    self.publish_mission_active()
                self.desired_cmd_pub.publish(Twist())
                goal_handle.canceled()
                result.error_code = 0
                result.error_msg = 'Navigation cancelled'
                return result

            with self.lock:
                state = self.nav_state
                goal = self.goal_xy
                rec = self.recoveries

            pose = self._get_robot_pose_map()
            if pose is not None and goal is not None:
                rx, ry, ryaw = pose
                dist_rem = float(math.hypot(goal[0] - rx, goal[1] - ry))
                feedback.current_pose.header.stamp = self.get_clock().now().to_msg()
                feedback.current_pose.header.frame_id = 'map'
                feedback.current_pose.pose.position.x = rx
                feedback.current_pose.pose.position.y = ry
                feedback.current_pose.pose.position.z = 1.0
                feedback.current_pose.pose.orientation.z = math.sin(ryaw * 0.5)
                feedback.current_pose.pose.orientation.w = math.cos(ryaw * 0.5)
                elapsed = time.monotonic() - start_time
                feedback.navigation_time.sec = int(elapsed)
                feedback.navigation_time.nanosec = int((elapsed - int(elapsed)) * 1e9)
                feedback.distance_remaining = dist_rem
                feedback.number_of_recoveries = int(rec)
                goal_handle.publish_feedback(feedback)

            if state == 'GOAL_REACHED':
                goal_handle.succeed()
                result.error_code = NavigateToPose.Result.NONE
                result.error_msg = 'Goal reached'
                return result

            if state in ('FAILED', 'CANCELLED'):
                goal_handle.abort()
                result.error_code = 1
                result.error_msg = f'Navigation ended in state {state}'
                return result

            time.sleep(0.2)

        goal_handle.abort()
        result.error_code = 1
        result.error_msg = 'ROS shutdown'
        return result


def main(args=None):
    rclpy.init(args=args)
    node = NavigationInterfaceNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)

    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
