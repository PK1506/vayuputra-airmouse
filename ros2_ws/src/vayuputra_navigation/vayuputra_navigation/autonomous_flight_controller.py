import math
import time
from typing import Optional

import rclpy
from geometry_msgs.msg import Twist
from px4_msgs.msg import (
    FailsafeFlags,
    OffboardControlMode,
    TelemetryStatus,
    TrajectorySetpoint,
    VehicleCommand,
    VehicleCommandAck,
    VehicleLandDetected,
    VehicleLocalPosition,
    VehicleStatus,
)
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from std_msgs.msg import Bool, String


def _wrap_angle(angle: float) -> float:
    return math.atan2(math.sin(angle), math.cos(angle))


class AutonomousFlightController(Node):
    """PX4 Offboard autonomous flight controller for ROS 2 navigation."""

    def __init__(self):
        super().__init__('autonomous_flight_controller')

        self.declare_parameter('cruise_altitude_m', 1.0)
        self.declare_parameter('max_horiz_speed', 1.0)
        self.declare_parameter('max_horiz_accel', 0.85)
        self.declare_parameter('max_horiz_decel', 1.40)
        self.declare_parameter('max_yaw_rate', 1.0)
        self.declare_parameter('cmd_vel_timeout_sec', 0.5)
        self.declare_parameter('telemetry_timeout_sec', 1.5)
        self.declare_parameter('land_on_goal', False)

        self.cruise_altitude_m = float(self.get_parameter('cruise_altitude_m').value)
        self.max_horiz_speed = float(self.get_parameter('max_horiz_speed').value)
        self.max_horiz_accel = float(self.get_parameter('max_horiz_accel').value)
        self.max_horiz_decel = float(self.get_parameter('max_horiz_decel').value)
        self.max_yaw_rate = float(self.get_parameter('max_yaw_rate').value)
        self.cmd_vel_timeout_sec = float(self.get_parameter('cmd_vel_timeout_sec').value)
        self.telemetry_timeout_sec = float(self.get_parameter('telemetry_timeout_sec').value)
        self.land_on_goal = bool(self.get_parameter('land_on_goal').value)

        px4_qos = QoSProfile(
            depth=10,
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.VOLATILE,
        )

        # PX4 telemetry subscribers
        self.vehicle_status: Optional[VehicleStatus] = None
        self.local_position: Optional[VehicleLocalPosition] = None
        self.failsafe_flags: Optional[FailsafeFlags] = None
        self.land_detected: Optional[VehicleLandDetected] = None
        self.last_status_wall: float = 0.0
        self.last_pos_wall: float = 0.0
        self.last_px4_timestamp_us: int = 0

        self.status_sub = self.create_subscription(
            VehicleStatus,
            '/fmu/out/vehicle_status_v4',
            self.status_callback,
            qos_profile=px4_qos,
        )
        self.position_sub = self.create_subscription(
            VehicleLocalPosition,
            '/fmu/out/vehicle_local_position_v1',
            self.position_callback,
            qos_profile=px4_qos,
        )
        self.failsafe_sub = self.create_subscription(
            FailsafeFlags,
            '/fmu/out/failsafe_flags',
            self.failsafe_callback,
            qos_profile=px4_qos,
        )
        self.ack_sub = self.create_subscription(
            VehicleCommandAck,
            '/fmu/out/vehicle_command_ack_v1',
            self.ack_callback,
            qos_profile=px4_qos,
        )
        self.land_sub = self.create_subscription(
            VehicleLandDetected,
            '/fmu/out/vehicle_land_detected',
            self.land_callback,
            qos_profile=px4_qos,
        )

        # Navigation subscribers
        self.cmd_vel = Twist()
        self.last_cmd_vel_wall: float = 0.0
        self.mission_active: bool = False

        self.cmd_vel_sub = self.create_subscription(
            Twist,
            '/navigation/cmd_vel',
            self.cmd_vel_callback,
            10,
        )
        self.mission_active_sub = self.create_subscription(
            Bool,
            '/navigation/mission_active',
            self.mission_active_callback,
            10,
        )

        # PX4 command & setpoint publishers
        self.telemetry_pub = self.create_publisher(
            TelemetryStatus, '/fmu/in/telemetry_status', 10
        )
        self.offboard_mode_pub = self.create_publisher(
            OffboardControlMode, '/fmu/in/offboard_control_mode', 10
        )
        self.trajectory_pub = self.create_publisher(
            TrajectorySetpoint, '/fmu/in/trajectory_setpoint', 10
        )
        self.command_pub = self.create_publisher(
            VehicleCommand, '/fmu/in/vehicle_command', 10
        )
        self.flight_state_pub = self.create_publisher(
            String, '/navigation/flight_state', 10
        )

        # Controller state
        self.flight_state = 'INIT'
        self.last_published_state: Optional[str] = None
        self.offboard_stream_count = 0
        self.last_mode_cmd_wall = 0.0
        self.last_arm_cmd_wall = 0.0
        self.last_land_cmd_wall = 0.0
        self.invalid_pos_since: Optional[float] = None

        self.takeoff_x_ned = 0.0
        self.takeoff_y_ned = 0.0
        self.cruise_z_ned = -self.cruise_altitude_m
        self.hold_x_ned: Optional[float] = None
        self.filt_vx_flu: float = 0.0
        self.filt_vy_flu: float = 0.0
        self.hold_y_ned: Optional[float] = None
        self.hold_yaw_ned: float = 0.0
        self.target_yaw_ned: float = 0.0
        self.last_control_wall = time.monotonic()

        self.control_timer = self.create_timer(0.05, self.control_loop)       # 20 Hz
        self.telemetry_timer = self.create_timer(0.5, self.publish_telemetry)  # 2 Hz
        self.diag_timer = self.create_timer(2.0, self.monitor_status)          # 0.5 Hz

        self.get_logger().info('Autonomous Flight Controller started — PX4 Offboard active')

    def _px4_timestamp_us(self) -> int:
        if self.last_px4_timestamp_us > 0:
            return self.last_px4_timestamp_us
        return int(time.time() * 1e6)

    def status_callback(self, msg: VehicleStatus):
        self.vehicle_status = msg
        self.last_status_wall = time.monotonic()
        if msg.timestamp > 0:
            self.last_px4_timestamp_us = int(msg.timestamp)

    def position_callback(self, msg: VehicleLocalPosition):
        self.local_position = msg
        self.last_pos_wall = time.monotonic()
        if msg.timestamp > 0:
            self.last_px4_timestamp_us = int(msg.timestamp)

    def failsafe_callback(self, msg: FailsafeFlags):
        self.failsafe_flags = msg

    def land_callback(self, msg: VehicleLandDetected):
        self.land_detected = msg

    def ack_callback(self, msg: VehicleCommandAck):
        if msg.result != VehicleCommandAck.VEHICLE_CMD_RESULT_ACCEPTED:
            self.get_logger().warning(
                f'PX4 Command {msg.command} rejected/failed: result={msg.result}, param1={msg.result_param1}'
            )

    def cmd_vel_callback(self, msg: Twist):
        self.cmd_vel = msg
        self.last_cmd_vel_wall = time.monotonic()

    def mission_active_callback(self, msg: Bool):
        prev = self.mission_active
        self.mission_active = bool(msg.data)
        if self.mission_active and not prev:
            self.get_logger().info('Navigation mission activated — preparing Offboard flight')
        elif not self.mission_active and prev:
            self.get_logger().info('Navigation mission deactivated — holding position')

    def _set_flight_state(self, state: str):
        self.flight_state = state
        if state != self.last_published_state:
            msg = String()
            msg.data = state
            self.flight_state_pub.publish(msg)
            self.last_published_state = state

    def _is_position_valid(self, now: float) -> bool:
        if self.local_position is None:
            return False
        if (now - self.last_pos_wall) > self.telemetry_timeout_sec:
            return False
        pos = self.local_position
        if not (pos.xy_valid and pos.z_valid and pos.v_xy_valid and pos.v_z_valid):
            return False
        return (
            math.isfinite(pos.x)
            and math.isfinite(pos.y)
            and math.isfinite(pos.z)
            and math.isfinite(pos.heading)
        )

    def _active_failsafe_reasons(self) -> str:
        f = self.failsafe_flags
        if f is None:
            return 'unknown'
        checks = [
            ('angular_velocity_invalid', f.angular_velocity_invalid),
            ('attitude_invalid', f.attitude_invalid),
            ('local_altitude_invalid', f.local_altitude_invalid),
            ('local_position_invalid', f.local_position_invalid),
            ('local_velocity_invalid', f.local_velocity_invalid),
            ('home_position_invalid', f.home_position_invalid),
            ('offboard_signal_lost', f.offboard_control_signal_lost),
            ('manual_control_lost', f.manual_control_signal_lost),
            ('gcs_connection_lost', f.gcs_connection_lost),
            ('battery_unhealthy', f.battery_unhealthy),
            ('fd_critical_failure', f.fd_critical_failure),
            ('gnss_lost', f.gnss_lost),
        ]
        active = [name for name, val in checks if val]
        return ', '.join(active) if active else 'none'

    def publish_telemetry(self):
        msg = TelemetryStatus()
        msg.timestamp = self._px4_timestamp_us()
        msg.type = TelemetryStatus.LINK_TYPE_GENERIC
        msg.heartbeat_type_gcs = True
        msg.heartbeat_type_onboard_controller = True
        self.telemetry_pub.publish(msg)

    def _send_vehicle_command(self, command: int, param1: float = 0.0, param2: float = 0.0):
        msg = VehicleCommand()
        msg.timestamp = self._px4_timestamp_us()
        msg.command = int(command)
        msg.param1 = float(param1)
        msg.param2 = float(param2)
        msg.target_system = 1
        msg.target_component = 1
        msg.source_system = 1
        msg.source_component = 1
        msg.from_external = True
        self.command_pub.publish(msg)

    def _publish_position_setpoint(
        self, x_ned: float, y_ned: float, z_ned: float, yaw_ned: float, yawspeed_ned: float = math.nan
    ):
        ts = self._px4_timestamp_us()
        ocm = OffboardControlMode()
        ocm.timestamp = ts
        ocm.position = True
        ocm.velocity = False
        self.offboard_mode_pub.publish(ocm)

        sp = TrajectorySetpoint()
        sp.timestamp = ts
        sp.position = [float(x_ned), float(y_ned), float(z_ned)]
        sp.velocity = [math.nan, math.nan, math.nan]
        sp.acceleration = [math.nan, math.nan, math.nan]
        sp.jerk = [math.nan, math.nan, math.nan]
        sp.yaw = float(yaw_ned)
        sp.yawspeed = float(yawspeed_ned)
        self.trajectory_pub.publish(sp)
        self.offboard_stream_count += 1

    def _publish_velocity_alt_setpoint(
        self, vx_ned: float, vy_ned: float, z_ned: float, yaw_ned: float, yawspeed_ned: float
    ):
        ts = self._px4_timestamp_us()
        ocm = OffboardControlMode()
        ocm.timestamp = ts
        ocm.position = True
        ocm.velocity = True
        self.offboard_mode_pub.publish(ocm)

        sp = TrajectorySetpoint()
        sp.timestamp = ts
        sp.position = [math.nan, math.nan, float(z_ned)]
        sp.velocity = [float(vx_ned), float(vy_ned), math.nan]
        sp.acceleration = [math.nan, math.nan, math.nan]
        sp.jerk = [math.nan, math.nan, math.nan]
        sp.yaw = float(yaw_ned)
        sp.yawspeed = float(yawspeed_ned)
        self.trajectory_pub.publish(sp)
        self.offboard_stream_count += 1

    def control_loop(self):
        now = time.monotonic()
        dt = max(0.005, min(0.2, now - self.last_control_wall))
        self.last_control_wall = now

        if self.vehicle_status is None or (now - self.last_status_wall) > self.telemetry_timeout_sec:
            self._set_flight_state('INIT')
            return

        status = self.vehicle_status
        pos_valid = self._is_position_valid(now)
        armed = status.arming_state == VehicleStatus.ARMING_STATE_ARMED
        in_offboard = status.nav_state == VehicleStatus.NAVIGATION_STATE_OFFBOARD

        if not pos_valid:
            if self.invalid_pos_since is None:
                self.invalid_pos_since = now
            self._set_flight_state('INVALID_DATA')
            if armed and (now - self.invalid_pos_since) > 1.5 and (now - self.last_land_cmd_wall) > 2.0:
                self.get_logger().error('Position invalid while armed — commanding emergency LAND')
                self._send_vehicle_command(VehicleCommand.VEHICLE_CMD_NAV_LAND)
                self.last_land_cmd_wall = now
            return
        self.invalid_pos_since = None

        pos = self.local_position

        if status.failsafe:
            self._set_flight_state('FAILSAFE')
            self.hold_x_ned = None
            return

        # Disarmed state: keep streaming offboard heartbeat setpoint, arm only when mission active & ready
        if not armed:
            self.hold_x_ned = None
            self.takeoff_x_ned = float(pos.x)
            self.takeoff_y_ned = float(pos.y)
            self.cruise_z_ned = float(pos.z) - self.cruise_altitude_m
            self.hold_yaw_ned = float(pos.heading)
            self.target_yaw_ned = float(pos.heading)

            self._publish_position_setpoint(
                self.takeoff_x_ned, self.takeoff_y_ned, self.cruise_z_ned, self.hold_yaw_ned
            )

            if not status.pre_flight_checks_pass:
                self._set_flight_state('PREFLIGHT_WAIT')
                return

            if not self.mission_active:
                self._set_flight_state('READY_ON_GROUND')
                return

            if self.offboard_stream_count < 20:
                self._set_flight_state('ENGAGING_OFFBOARD')
                return

            if not (in_offboard and status.accepts_offboard_setpoints):
                self._set_flight_state('ENGAGING_OFFBOARD')
                if (now - self.last_mode_cmd_wall) >= 1.0:
                    self._send_vehicle_command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
                    self.last_mode_cmd_wall = now
                return

            self._set_flight_state('ARMING')
            if (now - self.last_arm_cmd_wall) >= 1.0:
                self._send_vehicle_command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1.0, 0.0)
                self.last_arm_cmd_wall = now
            return

        # Armed, verify Offboard mode
        if not (in_offboard and status.accepts_offboard_setpoints):
            self._publish_position_setpoint(float(pos.x), float(pos.y), self.cruise_z_ned, float(pos.heading))
            if self.mission_active and (now - self.last_mode_cmd_wall) >= 1.0:
                self._set_flight_state('ENGAGING_OFFBOARD')
                self._send_vehicle_command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
                self.last_mode_cmd_wall = now
            elif status.nav_state == VehicleStatus.NAVIGATION_STATE_AUTO_LAND:
                self._set_flight_state('LANDING')
            return

        # Takeoff phase until reaching cruise altitude
        alt_err = abs(float(pos.z) - self.cruise_z_ned)
        if self.flight_state in ('ARMING', 'ENGAGING_OFFBOARD', 'TAKING_OFF', 'READY_ON_GROUND', 'PREFLIGHT_WAIT'):
            if alt_err > 0.12:
                self._set_flight_state('TAKING_OFF')
                self._publish_position_setpoint(
                    self.takeoff_x_ned, self.takeoff_y_ned, self.cruise_z_ned, self.hold_yaw_ned
                )
                return
            self.hold_x_ned = float(pos.x)
            self.hold_y_ned = float(pos.y)
            self.hold_yaw_ned = float(pos.heading)
            self.target_yaw_ned = float(pos.heading)

        if not self.mission_active:
            if self.land_on_goal:
                self._set_flight_state('LANDING')
                if (now - self.last_land_cmd_wall) >= 2.0:
                    self._send_vehicle_command(VehicleCommand.VEHICLE_CMD_NAV_LAND)
                    self.last_land_cmd_wall = now
                return

            self._set_flight_state('HOVERING')
            self.filt_vx_flu = 0.0
            self.filt_vy_flu = 0.0
            if self.hold_x_ned is None or self.hold_y_ned is None:
                self.hold_x_ned = float(pos.x)
                self.hold_y_ned = float(pos.y)
                self.hold_yaw_ned = float(pos.heading)
            self._publish_position_setpoint(
                self.hold_x_ned, self.hold_y_ned, self.cruise_z_ned, self.hold_yaw_ned
            )
            return

        self._set_flight_state('READY')
        cmd_fresh = (now - self.last_cmd_vel_wall) <= self.cmd_vel_timeout_sec
        cmd = self.cmd_vel if cmd_fresh else Twist()

        vx_flu = float(cmd.linear.x) if math.isfinite(cmd.linear.x) else 0.0
        vy_flu = float(cmd.linear.y) if math.isfinite(cmd.linear.y) else 0.0
        vz_flu = float(cmd.linear.z) if math.isfinite(cmd.linear.z) else 0.0
        wz_flu = float(cmd.angular.z) if math.isfinite(cmd.angular.z) else 0.0

        speed_xy = math.hypot(vx_flu, vy_flu)
        if speed_xy > self.max_horiz_speed:
            scale = self.max_horiz_speed / speed_xy
            vx_flu *= scale
            vy_flu *= scale
        wz_flu = max(-self.max_yaw_rate, min(self.max_yaw_rate, wz_flu))

        if abs(vx_flu) < 0.03 and abs(vy_flu) < 0.03 and abs(vz_flu) < 0.02 and abs(wz_flu) < 0.02:
            self.filt_vx_flu = 0.0
            self.filt_vy_flu = 0.0
            if self.hold_x_ned is None or self.hold_y_ned is None:
                self.hold_x_ned = float(pos.x)
                self.hold_y_ned = float(pos.y)
                self.hold_yaw_ned = float(pos.heading)
            self._publish_position_setpoint(
                self.hold_x_ned, self.hold_y_ned, self.cruise_z_ned, self.hold_yaw_ned
            )
            return

        yaw_ned = float(pos.heading)
        if abs(vz_flu) >= 0.02:
            self.cruise_z_ned = max(-2.5, min(-0.5, self.cruise_z_ned - vz_flu * dt))

        yawspeed_ned = -wz_flu
        self.target_yaw_ned = _wrap_angle(self.target_yaw_ned + yawspeed_ned * dt)
        # Keep yaw setpoint bounded around actual heading to avoid windup
        yaw_lead = _wrap_angle(self.target_yaw_ned - yaw_ned)
        if abs(yaw_lead) > 0.45:
            self.target_yaw_ned = _wrap_angle(yaw_ned + math.copysign(0.45, yaw_lead))

        # Pure yaw / altitude turn-in-place: lock XY position hold so drone never coasts into corners
        if speed_xy < 0.03:
            self.filt_vx_flu = 0.0
            self.filt_vy_flu = 0.0
            if self.hold_x_ned is None or self.hold_y_ned is None:
                self.hold_x_ned = float(pos.x)
                self.hold_y_ned = float(pos.y)
            self.hold_yaw_ned = self.target_yaw_ned
            self._publish_position_setpoint(
                self.hold_x_ned, self.hold_y_ned, self.cruise_z_ned, self.target_yaw_ned, yawspeed_ned
            )
            return

        # Slew-rate limit horizontal velocity changes for smooth acceleration/deceleration
        dvx = vx_flu - self.filt_vx_flu
        dvy = vy_flu - self.filt_vy_flu
        dv = math.hypot(dvx, dvy)
        cur_spd = math.hypot(self.filt_vx_flu, self.filt_vy_flu)
        max_dv = (self.max_horiz_decel if speed_xy < cur_spd else self.max_horiz_accel) * dt
        if dv > max_dv and dv > 1e-6:
            scale_dv = max_dv / dv
            self.filt_vx_flu += dvx * scale_dv
            self.filt_vy_flu += dvy * scale_dv
        else:
            self.filt_vx_flu = vx_flu
            self.filt_vy_flu = vy_flu
        vx_flu = self.filt_vx_flu
        vy_flu = self.filt_vy_flu

        # Clear hover latch when actively translating
        self.hold_x_ned = None
        self.hold_y_ned = None

        cy = math.cos(yaw_ned)
        sy = math.sin(yaw_ned)

        # Body FLU (vx forward, vy left) -> PX4 NED (vx north, vy east)
        vx_ned = vx_flu * cy + vy_flu * sy
        vy_ned = vx_flu * sy - vy_flu * cy

        self._publish_velocity_alt_setpoint(
            vx_ned, vy_ned, self.cruise_z_ned, self.target_yaw_ned, yawspeed_ned
        )

    def monitor_status(self):
        if self.vehicle_status is None:
            self.get_logger().warning('Waiting for PX4 vehicle status...')
            return

        if self.local_position is None:
            self.get_logger().warning('Waiting for PX4 local position...')
            return

        status = self.vehicle_status
        position = self.local_position

        self.get_logger().info(
            f'State={self.flight_state} | Arming={status.arming_state} | '
            f'Nav={status.nav_state} | Preflight={status.pre_flight_checks_pass} | '
            f'Offboard={status.accepts_offboard_setpoints} | Failsafe={status.failsafe}'
        )

        if not status.pre_flight_checks_pass or status.failsafe:
            self.get_logger().info(f'PX4 failsafe/check flags: {self._active_failsafe_reasons()}')

        self.get_logger().info(
            f'Local position (NED): X={position.x:.2f}, Y={position.y:.2f}, Z={position.z:.2f}, '
            f'valid=({position.xy_valid},{position.z_valid})'
        )


def main(args=None):
    rclpy.init(args=args)
    node = AutonomousFlightController()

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
