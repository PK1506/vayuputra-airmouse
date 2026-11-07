import threading
import rclpy

from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from px4_msgs.msg import (
    VehicleStatus,
    BatteryStatus,
    VehicleLocalPosition,
)


class PX4ROS2Bridge(Node):

    def __init__(self):
        super().__init__("vayuputra_gcs_bridge")

        self.data = {
            "connected": False,
            "vehicle_status": None,
            "battery": None,
            "local_position": None,
        }

        self.create_subscription(
            VehicleStatus,
            "/fmu/out/vehicle_status_v4",
            self.vehicle_status_callback,
            qos_profile_sensor_data,
        )

        self.create_subscription(
            BatteryStatus,
            "/fmu/out/battery_status_v1",
            self.battery_callback,
            qos_profile_sensor_data,
        )

        self.create_subscription(
            VehicleLocalPosition,
            "/fmu/out/vehicle_local_position_v1",
            self.position_callback,
            qos_profile_sensor_data,
        )

        self.get_logger().info("VAYUPUTRA ROS 2 bridge started")

    def vehicle_status_callback(self, msg):
        self.data["vehicle_status"] = {
            "arming_state": int(msg.arming_state),
            "nav_state": int(msg.nav_state),
            "failsafe": bool(msg.failsafe),
            "pre_flight_checks_pass": bool(msg.pre_flight_checks_pass),
        }
        self.data["connected"] = True

    def battery_callback(self, msg):
        self.data["battery"] = {
            "connected": bool(msg.connected),
            "voltage_v": float(msg.voltage_v),
            "remaining_percent": float(msg.remaining) * 100.0,
            "warning": int(msg.warning),
            "faults": int(msg.faults),
        }

    def position_callback(self, msg):
        self.data["local_position"] = {
            "x": float(msg.x),
            "y": float(msg.y),
            "z": float(msg.z),
            "vx": float(msg.vx),
            "vy": float(msg.vy),
            "vz": float(msg.vz),
            "heading_rad": float(msg.heading),
            "xy_valid": bool(msg.xy_valid),
            "z_valid": bool(msg.z_valid),
        }


class ROS2BridgeManager:

    def __init__(self):
        self.node = None
        self.thread = None
        self.ready = False

    def start(self):
        if self.thread and self.thread.is_alive():
            return

        if not rclpy.ok():
            rclpy.init()

        self.node = PX4ROS2Bridge()

        self.thread = threading.Thread(
            target=rclpy.spin,
            args=(self.node,),
            daemon=True,
        )
        self.thread.start()
        self.ready = True

    def get_data(self):
        if not self.node:
            return {"connected": False}

        return {
            "connected": self.node.data["connected"],
            "vehicle_status": self.node.data["vehicle_status"],
            "battery": self.node.data["battery"],
            "local_position": self.node.data["local_position"],
        }

    def stop(self):
        if self.node:
            self.node.destroy_node()
            self.node = None

        if rclpy.ok():
            rclpy.shutdown()

        self.ready = False


ros2_bridge = ROS2BridgeManager()
