import math
import time
from typing import Optional

import numpy as np
import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String


def _wrap_angle(angle: float) -> float:
    return math.atan2(math.sin(angle), math.cos(angle))


class ObstacleAvoidanceNode(Node):
    """Reactive LiDAR-based local obstacle avoidance and safety velocity filter."""

    def __init__(self):
        super().__init__('obstacle_avoidance_node')

        self.declare_parameter('lidar_offset_x', 0.12)
        self.declare_parameter('lidar_offset_y', 0.0)
        self.declare_parameter('corridor_half_width', 0.44)
        self.declare_parameter('narrow_corridor_half_width', 0.34)
        self.declare_parameter('safe_forward_dist', 1.15)
        self.declare_parameter('safe_release_dist', 1.45)
        self.declare_parameter('corridor_safe_forward_dist', 0.85)
        self.declare_parameter('corridor_safe_release_dist', 1.00)
        self.declare_parameter('min_safe_clearance', 0.58)
        self.declare_parameter('lookahead_dist', 2.5)
        self.declare_parameter('emergency_dist', 0.48)
        self.declare_parameter('corridor_emergency_dist', 0.44)
        self.declare_parameter('max_avoid_speed', 0.40)
        self.declare_parameter('max_corridor_speed', 0.32)
        self.declare_parameter('max_yaw_rate', 0.85)
        self.declare_parameter('yaw_gain', 1.4)
        self.declare_parameter('avoid_hold_sec', 0.50)
        self.declare_parameter('scan_timeout_sec', 0.6)
        self.declare_parameter('cmd_timeout_sec', 0.6)

        self.lidar_offset_x = float(self.get_parameter('lidar_offset_x').value)
        self.lidar_offset_y = float(self.get_parameter('lidar_offset_y').value)
        self.corridor_half_width = float(self.get_parameter('corridor_half_width').value)
        self.narrow_corridor_half_width = float(self.get_parameter('narrow_corridor_half_width').value)
        self.safe_forward_dist = float(self.get_parameter('safe_forward_dist').value)
        self.safe_release_dist = float(self.get_parameter('safe_release_dist').value)
        self.corridor_safe_forward_dist = float(self.get_parameter('corridor_safe_forward_dist').value)
        self.corridor_safe_release_dist = float(self.get_parameter('corridor_safe_release_dist').value)
        self.min_safe_clearance = float(self.get_parameter('min_safe_clearance').value)
        self.lookahead_dist = float(self.get_parameter('lookahead_dist').value)
        self.emergency_dist = float(self.get_parameter('emergency_dist').value)
        self.corridor_emergency_dist = float(self.get_parameter('corridor_emergency_dist').value)
        self.max_avoid_speed = float(self.get_parameter('max_avoid_speed').value)
        self.max_corridor_speed = float(self.get_parameter('max_corridor_speed').value)
        self.max_yaw_rate = float(self.get_parameter('max_yaw_rate').value)
        self.yaw_gain = float(self.get_parameter('yaw_gain').value)
        self.avoid_hold_sec = float(self.get_parameter('avoid_hold_sec').value)
        self.scan_timeout_sec = float(self.get_parameter('scan_timeout_sec').value)
        self.cmd_timeout_sec = float(self.get_parameter('cmd_timeout_sec').value)

        # Precompute candidate angles in [-125 deg, +125 deg]
        self.candidate_angles = np.deg2rad(np.arange(-125.0, 126.0, 5.0))
        self.cos_cand = np.cos(self.candidate_angles)
        self.sin_cand = np.sin(self.candidate_angles)

        self.latest_scan: Optional[LaserScan] = None
        self.last_scan_wall: float = 0.0
        self.pts_x: Optional[np.ndarray] = None
        self.pts_y: Optional[np.ndarray] = None
        self.pts_r: Optional[np.ndarray] = None
        self.pts_phi: Optional[np.ndarray] = None

        self.desired_cmd = Twist()
        self.last_cmd_wall: float = 0.0
        self.flight_state = 'INIT'
        self.obstacle_status_text = 'UNKNOWN'

        self.previous_decision_tag: Optional[str] = None
        self.prev_avoid_theta: Optional[float] = None
        self.last_avoid_wz: float = 0.0
        self.last_loop_wall: float = time.monotonic()
        self.avoid_until_wall: float = 0.0

        self.obstacle_sub = self.create_subscription(
            String,
            '/obstacle_status',
            self.obstacle_callback,
            10,
        )
        self.scan_sub = self.create_subscription(
            LaserScan,
            '/scan',
            self.scan_callback,
            10,
        )
        self.desired_cmd_sub = self.create_subscription(
            Twist,
            '/navigation/desired_cmd_vel',
            self.desired_cmd_callback,
            10,
        )
        self.flight_state_sub = self.create_subscription(
            String,
            '/navigation/flight_state',
            self.flight_state_callback,
            10,
        )

        self.status_pub = self.create_publisher(String, '/avoidance_status', 10)
        self.cmd_vel_pub = self.create_publisher(Twist, '/navigation/cmd_vel', 10)

        self.timer = self.create_timer(0.05, self.control_loop)  # 20 Hz

        self.get_logger().info('Vayuputra Local Obstacle Avoidance Node Started')

    def obstacle_callback(self, msg: String):
        self.obstacle_status_text = msg.data.split('|')[0].strip()

    def desired_cmd_callback(self, msg: Twist):
        self.desired_cmd = msg
        self.last_cmd_wall = time.monotonic()

    def flight_state_callback(self, msg: String):
        self.flight_state = msg.data.split('|')[0].strip()

    def scan_callback(self, msg: LaserScan):
        ranges = np.asarray(msg.ranges, dtype=np.float64)
        angles = msg.angle_min + np.arange(len(ranges), dtype=np.float64) * msg.angle_increment

        valid = (
            np.isfinite(ranges)
            & (ranges >= max(float(msg.range_min), 0.05))
            & (ranges <= float(msg.range_max))
        )
        if not np.any(valid):
            self.pts_x = np.empty(0, dtype=np.float64)
            self.pts_y = np.empty(0, dtype=np.float64)
            self.pts_r = np.empty(0, dtype=np.float64)
            self.pts_phi = np.empty(0, dtype=np.float64)
        else:
            r_v = ranges[valid]
            a_v = angles[valid]
            self.pts_x = r_v * np.cos(a_v) + self.lidar_offset_x
            self.pts_y = r_v * np.sin(a_v) + self.lidar_offset_y
            self.pts_r = np.hypot(self.pts_x, self.pts_y)
            self.pts_phi = a_v

        self.latest_scan = msg
        self.last_scan_wall = time.monotonic()

    def _publish_status(self, tag: str, full_msg: str):
        if tag != self.previous_decision_tag:
            msg = String()
            msg.data = full_msg
            self.status_pub.publish(msg)
            self.get_logger().info(f'Avoidance decision: {full_msg}')
            self.previous_decision_tag = tag

    def _evaluate_direction(self, theta: float, half_width: float) -> tuple[float, float]:
        """Return (forward_clearance, side_margin) for heading theta in base_link frame."""
        if self.pts_x is None or len(self.pts_x) == 0:
            return self.lookahead_dist, 0.8

        c = math.cos(theta)
        s = math.sin(theta)
        along = self.pts_x * c + self.pts_y * s
        perp = np.abs(-self.pts_x * s + self.pts_y * c)

        corridor_mask = (along > -0.25) & (perp < half_width)
        if np.any(corridor_mask):
            clearance = float(np.min(along[corridor_mask]))
            clearance = max(0.0, min(self.lookahead_dist, clearance))
        else:
            clearance = self.lookahead_dist

        side_mask = (along > -0.25) & (along < 1.1)
        if np.any(side_mask):
            side_margin = float(np.min(perp[side_mask]))
            side_margin = max(0.0, min(0.8, side_margin))
        else:
            side_margin = 0.8
        return clearance, side_margin

    def _evaluate_all_candidates(self, half_width: float) -> tuple[np.ndarray, np.ndarray]:
        """Vectorized clearance and side margin across all candidate angles."""
        n_cand = len(self.candidate_angles)
        if self.pts_x is None or len(self.pts_x) == 0:
            return (
                np.full(n_cand, self.lookahead_dist, dtype=np.float64),
                np.full(n_cand, 0.8, dtype=np.float64),
            )

        # Shapes: (n_cand, n_pts)
        along = self.cos_cand[:, None] * self.pts_x[None, :] + self.sin_cand[:, None] * self.pts_y[None, :]
        perp = np.abs(-self.sin_cand[:, None] * self.pts_x[None, :] + self.cos_cand[:, None] * self.pts_y[None, :])

        corridor_mask = (along > -0.25) & (perp < half_width)
        masked_along = np.where(corridor_mask, along, self.lookahead_dist)
        clearances = np.clip(np.min(masked_along, axis=1), 0.0, self.lookahead_dist)

        side_mask = (along > -0.25) & (along < 1.1)
        masked_perp = np.where(side_mask, perp, 0.8)
        side_margins = np.clip(np.min(masked_perp, axis=1), 0.0, 0.8)
        return clearances, side_margins

    def _apply_emergency_shield(self, cmd: Twist, em_dist: float) -> tuple[Twist, Optional[float]]:
        """Prevent collision if any LiDAR point is closer than em_dist."""
        if self.pts_r is None or len(self.pts_r) == 0:
            return cmd, None

        min_idx = int(np.argmin(self.pts_r))
        min_r = float(self.pts_r[min_idx])
        if min_r >= em_dist:
            return cmd, min_r

        # Unit vector pointing from base_link toward closest obstacle
        obs_x = float(self.pts_x[min_idx])
        obs_y = float(self.pts_y[min_idx])
        norm = max(math.hypot(obs_x, obs_y), 1e-4)
        ux = obs_x / norm
        uy = obs_y / norm

        # Remove velocity component moving toward the obstacle
        proj = cmd.linear.x * ux + cmd.linear.y * uy
        if proj > 0.0:
            cmd.linear.x -= proj * ux
            cmd.linear.y -= proj * uy

        # Gentle repulsive push away from obstacle and crawl-speed cap near walls
        push = 0.35 * (em_dist - min_r) / em_dist + 0.14
        cmd.linear.x -= push * ux
        cmd.linear.y -= push * uy
        spd = math.hypot(cmd.linear.x, cmd.linear.y)
        if spd > 0.18:
            s = 0.18 / spd
            cmd.linear.x *= s
            cmd.linear.y *= s
        return cmd, min_r

    def _corridor_centering_vy(self) -> tuple[float, bool]:
        """Compute lateral centering/wall-buffer velocity and narrow-corridor flag."""
        if self.pts_r is None or len(self.pts_r) == 0 or self.pts_phi is None:
            return 0.0, False
        left_mask = (self.pts_phi >= math.radians(50.0)) & (self.pts_phi <= math.radians(120.0))
        right_mask = (self.pts_phi <= -math.radians(50.0)) & (self.pts_phi >= -math.radians(120.0))
        left_min = float(np.min(self.pts_r[left_mask])) if np.any(left_mask) else 1.5
        right_min = float(np.min(self.pts_r[right_mask])) if np.any(right_mask) else 1.5
        in_corridor = left_min < 0.85 and right_min < 0.85
        vy = 0.0
        if in_corridor:
            vy = max(-0.22, min(0.22, 0.70 * (left_min - right_min)))
        else:
            # One-sided corner/wall buffer: stay at least 0.52 m from side walls
            if left_min < 0.52:
                vy -= 0.75 * (0.52 - left_min)
            if right_min < 0.52:
                vy += 0.75 * (0.52 - right_min)
            vy = max(-0.22, min(0.22, vy))
        return vy, in_corridor

    def control_loop(self):
        now = time.monotonic()
        dt = max(0.01, min(0.2, now - self.last_loop_wall))
        self.last_loop_wall = now
        if self.prev_avoid_theta is not None:
            self.prev_avoid_theta = _wrap_angle(self.prev_avoid_theta - self.last_avoid_wz * dt)
        self.last_avoid_wz = 0.0
        scan_valid = (
            self.latest_scan is not None
            and (now - self.last_scan_wall) <= self.scan_timeout_sec
            and self.pts_r is not None
            and len(self.pts_r) > 0
        )

        if not scan_valid:
            self.cmd_vel_pub.publish(Twist())
            self._publish_status('HOLD_REQUESTED', 'HOLD_REQUESTED')
            self.prev_avoid_theta = None
            return

        # Do not command movement when flight controller is not airborne/ready
        if self.flight_state not in ('READY', 'HOVERING'):
            self.cmd_vel_pub.publish(Twist())
            self._publish_status('NAVIGATION_ALLOWED', 'NAVIGATION_ALLOWED')
            self.prev_avoid_theta = None
            return

        cmd_fresh = (now - self.last_cmd_wall) <= self.cmd_timeout_sec
        des = self.desired_cmd if cmd_fresh else Twist()

        v_des = math.hypot(des.linear.x, des.linear.y)
        out = Twist()
        out.linear.z = float(des.linear.z)

        center_vy, in_corridor = self._corridor_centering_vy()
        half_w = self.narrow_corridor_half_width if in_corridor else self.corridor_half_width
        em_dist = self.corridor_emergency_dist if in_corridor else self.emergency_dist

        # Hover / pure yaw request
        if v_des < 0.02:
            if now < self.avoid_until_wall and self.prev_avoid_theta is not None:
                yaw_hold = max(
                    -self.max_yaw_rate,
                    min(self.max_yaw_rate, self.yaw_gain * self.prev_avoid_theta),
                )
                out.angular.z = yaw_hold
                self.last_avoid_wz = yaw_hold
            else:
                out.angular.z = float(des.angular.z)
            out, min_r = self._apply_emergency_shield(out, em_dist)
            self.cmd_vel_pub.publish(out)
            if min_r is not None and min_r < em_dist:
                self._publish_status('AVOIDING', f'AVOIDING | emergency_repulse={min_r:.2f}m')
            elif now < self.avoid_until_wall and self.prev_avoid_theta is not None:
                self._publish_status('AVOIDING', 'AVOIDING | turning')
            else:
                self._publish_status('NAVIGATION_ALLOWED', 'NAVIGATION_ALLOWED')
                self.prev_avoid_theta = None
            return

        theta_des = math.atan2(des.linear.y, des.linear.x)

        # Keep travel inside the 270-deg LiDAR FOV: rotate in place if target is behind
        if abs(theta_des) > math.radians(105.0):
            out.angular.z = math.copysign(min(self.max_yaw_rate, max(0.5, abs(theta_des) * 0.9)), theta_des)
            out, _ = self._apply_emergency_shield(out, em_dist)
            self.cmd_vel_pub.publish(out)
            self._publish_status('AVOIDING', f'AVOIDING | align_fov={math.degrees(theta_des):.0f}deg')
            if now >= self.avoid_until_wall:
                self.prev_avoid_theta = None
            return

        des_clear, _ = self._evaluate_direction(theta_des, half_w)
        currently_avoiding = (self.prev_avoid_theta is not None) and (now < self.avoid_until_wall)
        fwd_thresh = self.corridor_safe_forward_dist if in_corridor else self.safe_forward_dist
        rel_thresh = self.corridor_safe_release_dist if in_corridor else self.safe_release_dist
        required_clear = rel_thresh if self.prev_avoid_theta is not None else fwd_thresh

        # Check if desired path is clear with hysteresis; side-wall closeness handled by shield + centering
        if not currently_avoiding and des_clear >= required_clear:
            scale = 1.0
            if des_clear < 1.4:
                scale = max(0.45, (des_clear - 0.35) / (1.4 - 0.35))
            vx = float(des.linear.x) * scale
            vy = float(des.linear.y) * scale + center_vy
            if in_corridor and abs(vx) > self.max_corridor_speed:
                vx = math.copysign(self.max_corridor_speed, vx)
            out.linear.x = vx
            out.linear.y = vy
            out.angular.z = float(des.angular.z)
            out, min_r = self._apply_emergency_shield(out, em_dist)
            self.cmd_vel_pub.publish(out)
            self.prev_avoid_theta = None
            if min_r is not None and min_r < em_dist:
                self._publish_status('AVOIDING', f'AVOIDING | wall_shield={min_r:.2f}m')
            else:
                self._publish_status('NAVIGATION_ALLOWED', 'NAVIGATION_ALLOWED')
            return

        # Desired heading is blocked -> evaluate forward-hemisphere polar headings (never U-turn >95 deg from goal)
        clearances, side_margins = self._evaluate_all_candidates(half_w)
        ang_to_des = np.abs(np.arctan2(np.sin(self.candidate_angles - theta_des), np.cos(self.candidate_angles - theta_des)))
        forward_hemisphere = ang_to_des <= math.radians(95.0)

        safe_mask = forward_hemisphere & (clearances >= 1.35)
        if not np.any(safe_mask):
            safe_mask = forward_hemisphere & (clearances >= 0.72)
        if not np.any(safe_mask):
            safe_mask = forward_hemisphere & (clearances >= self.min_safe_clearance)
        if not np.any(safe_mask):
            safe_mask = forward_hemisphere & (clearances >= 0.46)

        if np.any(safe_mask):
            best_idx = None
            best_cost = float('inf')
            for idx in np.flatnonzero(safe_mask):
                cand = float(self.candidate_angles[idx])
                ang_diff = abs(_wrap_angle(cand - theta_des))
                hist_diff = (
                    abs(_wrap_angle(cand - self.prev_avoid_theta))
                    if self.prev_avoid_theta is not None
                    else 0.0
                )
                wall_pen = max(0.0, 0.44 - float(side_margins[idx])) * 4.0
                capped_clear = min(float(clearances[idx]), 1.65)
                cost = (
                    2.2 * ang_diff
                    + 1.0 * hist_diff
                    - 1.0 * capped_clear
                    - 1.0 * float(side_margins[idx])
                    + wall_pen
                )
                if cost < best_cost:
                    best_cost = cost
                    best_idx = int(idx)

            theta_best = float(self.candidate_angles[best_idx])
            best_clear = float(clearances[best_idx])
            if self.prev_avoid_theta is None:
                self.avoid_until_wall = now + self.avoid_hold_sec
            self.prev_avoid_theta = theta_best

            # Yaw toward best gap so LiDAR stays facing travel direction
            yaw_cmd = max(-self.max_yaw_rate, min(self.max_yaw_rate, self.yaw_gain * theta_best))
            out.angular.z = yaw_cmd
            self.last_avoid_wz = yaw_cmd

            # Inside narrow corridors, turn in place until aligned within 28 deg; in open space allow 50 deg glide
            turn_limit = math.radians(28.0) if in_corridor else math.radians(50.0)
            if abs(theta_best) > turn_limit:
                out.linear.x = 0.0
                out.linear.y = 0.0
            else:
                speed = min(v_des, self.max_corridor_speed if in_corridor else self.max_avoid_speed)
                if abs(theta_best) > math.radians(20.0):
                    speed *= max(0.45, math.cos(theta_best))
                if best_clear < 1.0:
                    speed *= max(0.30, (best_clear - 0.35) / 0.65)
                out.linear.x = speed * math.cos(theta_best)
                out.linear.y = speed * math.sin(theta_best) + center_vy

            out, _ = self._apply_emergency_shield(out, em_dist)
            self.cmd_vel_pub.publish(out)
            self._publish_status(
                'AVOIDING',
                f'AVOIDING | angle={math.degrees(theta_best):.0f}deg | clear={best_clear:.2f}m',
            )
            return

        # Completely boxed in: rotate toward side with greater average clearance
        left_mask = (self.pts_phi >= math.radians(25.0)) & (self.pts_phi <= math.radians(125.0))
        right_mask = (self.pts_phi <= -math.radians(25.0)) & (self.pts_phi >= -math.radians(125.0))
        left_mean = float(np.mean(self.pts_r[left_mask])) if np.any(left_mask) else 0.0
        right_mean = float(np.mean(self.pts_r[right_mask])) if np.any(right_mask) else 0.0

        turn_dir = 1.0 if left_mean >= right_mean else -1.0
        out.angular.z = turn_dir * 0.75
        out, _ = self._apply_emergency_shield(out, em_dist)
        self.cmd_vel_pub.publish(out)
        self._publish_status('HOLD_REQUESTED', 'HOLD_REQUESTED')


def main(args=None):
    rclpy.init(args=args)
    node = ObstacleAvoidanceNode()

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
