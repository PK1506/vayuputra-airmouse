"""
Vayuputra AirMouse GCS - Drone Manager (MAVSDK 4.x Native Async Binding)
Connects to PX4 SITL / MAVLink via UDP port 14540.
Focus: GPS-denied indoor UAV telemetry & flight actions.
"""

import asyncio
import logging
from typing import Dict, Any, Optional, Set
from fastapi import WebSocket

from mavsdk.asyncio import Mavsdk, Configuration, ComponentType
from mavsdk.asyncio.system import System
from mavsdk.asyncio.plugins.action import ActionAsync, ActionError
from mavsdk.asyncio.plugins.telemetry import TelemetryAsync

logger = logging.getLogger("drone_manager")
logging.basicConfig(level=logging.INFO)


class DroneManager:
    def __init__(self, connection_url: str = "udpin://0.0.0.0:14540"):
        self.connection_url = connection_url
        self.mavsdk: Optional[Mavsdk] = None
        self.system: Optional[System] = None
        self.action: Optional[ActionAsync] = None
        self.telemetry: Optional[TelemetryAsync] = None

        self._running = False
        self._main_task: Optional[asyncio.Task] = None
        self._sub_tasks: list[asyncio.Task] = []
        self._active_websockets: Set[WebSocket] = set()

        # Telemetry State - Strictly real values, no synthetic fake telemetry
        self.state: Dict[str, Any] = {
            "connection": {
                "connected": False,
                "url": self.connection_url,
                "system_id": None,
                "vehicle_type": None,
                "autopilot_type": None,
                "last_heartbeat": None,
            },
            "status": {
                "armed": False,
                "flight_mode": "UNKNOWN",
                "in_air": False,
                "landed_state": "UNKNOWN",
            },
            "battery": {
                "voltage_v": None,
                "remaining_percent": None,
            },
            "attitude": {
                "roll_deg": None,
                "pitch_deg": None,
                "yaw_deg": None,
            },
            "heading": {
                "heading_deg": None,
            },
            # Primary Localization for GPS-denied indoor UAV:
            "local_position_ned": {
                "north_m": None,   # +X
                "east_m": None,    # +Y
                "down_m": None,    # +Z (Altitude = -down_m)
                "vx_m_s": None,    # Velocity North
                "vy_m_s": None,    # Velocity East
                "vz_m_s": None,    # Velocity Down
                "speed_m_s": None, # Horizontal speed
            },
            "altitude": {
                "relative_altitude_m": None,
                "amsl_altitude_m": None,
            },
            "odometry": {
                "frame_id": None,
                "x_m": None,
                "y_m": None,
                "z_m": None,
                "vx_m_s": None,
                "vy_m_s": None,
                "vz_m_s": None,
            },
            "health": {
                "is_gyrometer_calibration_ok": False,
                "is_accelerometer_calibration_ok": False,
                "is_magnetometer_calibration_ok": False,
                "is_local_position_ok": False, # Key indoor navigation indicator
                "is_global_position_ok": False,
                "is_armable": False,
            },
            "status_messages": [], # Recent autopilot status texts
        }

    async def start(self):
        """Starts the drone manager background loop."""
        if self._running:
            return
        self._running = True
        self._main_task = asyncio.create_task(self._lifecycle_loop())
        logger.info(f"DroneManager started. Listening for PX4 SITL on {self.connection_url}")

    async def stop(self):
        """Stops the drone manager and cancels all tasks."""
        self._running = False
        self._cancel_subscribers()
        if self._main_task:
            self._main_task.cancel()
            try:
                await self._main_task
            except asyncio.CancelledError:
                pass
        self._reset_state()
        logger.info("DroneManager stopped.")

    def _reset_state(self):
        """Resets telemetry state to disconnected defaults."""
        self.state["connection"]["connected"] = False
        self.state["connection"]["system_id"] = None
        self.state["connection"]["vehicle_type"] = None
        self.state["connection"]["autopilot_type"] = None
        self.state["status"]["armed"] = False
        self.state["status"]["flight_mode"] = "UNKNOWN"
        self.state["status"]["in_air"] = False
        self.state["status"]["landed_state"] = "UNKNOWN"
        self.state["battery"]["voltage_v"] = None
        self.state["battery"]["remaining_percent"] = None
        self.state["attitude"]["roll_deg"] = None
        self.state["attitude"]["pitch_deg"] = None
        self.state["attitude"]["yaw_deg"] = None
        self.state["heading"]["heading_deg"] = None
        self.state["local_position_ned"]["north_m"] = None
        self.state["local_position_ned"]["east_m"] = None
        self.state["local_position_ned"]["down_m"] = None
        self.state["local_position_ned"]["vx_m_s"] = None
        self.state["local_position_ned"]["vy_m_s"] = None
        self.state["local_position_ned"]["vz_m_s"] = None
        self.state["local_position_ned"]["speed_m_s"] = None
        self.state["altitude"]["relative_altitude_m"] = None
        self.state["health"]["is_local_position_ok"] = False
        self.state["health"]["is_armable"] = False

    def _cancel_subscribers(self):
        """Cancels all active telemetry subscriber tasks."""
        for t in self._sub_tasks:
            t.cancel()
        self._sub_tasks.clear()

    async def _lifecycle_loop(self):
        """Continuously manages connection to PX4 SITL and re-establishes on disconnect."""
        while self._running:
            try:
                # 1. Initialize MAVSDK instance
                config = Configuration.create_with_component_type(ComponentType.GROUND_STATION)
                self.mavsdk = Mavsdk(config)

                logger.info(f"Connecting to MAVLink endpoint: {self.connection_url}...")
                await self.mavsdk.add_any_connection(self.connection_url)

                # 2. Wait for first autopilot system
                while self._running:
                    system = await self.mavsdk.first_autopilot(timeout_s=2.0)
                    if system is not None:
                        self.system = system
                        break
                    await asyncio.sleep(0.5)

                if not self._running:
                    break

                logger.info("PX4 Autopilot discovered! Initializing plugins...")
                self.action = ActionAsync(self.system)
                self.telemetry = TelemetryAsync(self.system)

                # Update system info
                sys_id = await self.system.get_system_id()
                self.state["connection"]["connected"] = True
                self.state["connection"]["system_id"] = sys_id
                self.state["connection"]["last_heartbeat"] = asyncio.get_event_loop().time()

                try:
                    vtype = await self.system.vehicle_type()
                    self.state["connection"]["vehicle_type"] = vtype.name if hasattr(vtype, "name") else str(vtype)
                except Exception:
                    pass

                try:
                    aptype = await self.system.autopilot_type()
                    self.state["connection"]["autopilot_type"] = aptype.name if hasattr(aptype, "name") else str(aptype)
                except Exception:
                    pass

                logger.info(f"Connected to System ID: {sys_id}")

                # 3. Start telemetry subscribers
                self._cancel_subscribers()
                self._start_subscribers()

                # 4. Monitor connection state
                async for is_connected in self.system.is_connected_state():
                    self.state["connection"]["connected"] = is_connected
                    if not is_connected:
                        logger.warning("PX4 Autopilot disconnected.")
                        self._reset_state()
                        self._cancel_subscribers()
                        break
                    else:
                        self.state["connection"]["last_heartbeat"] = asyncio.get_event_loop().time()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in DroneManager lifecycle: {e}", exc_info=True)
                self._reset_state()
                self._cancel_subscribers()
                await asyncio.sleep(2.0)

    def _start_subscribers(self):
        """Launches all MAVSDK telemetry stream listeners."""
        self._sub_tasks = [
            asyncio.create_task(self._sub_armed()),
            asyncio.create_task(self._sub_flight_mode()),
            asyncio.create_task(self._sub_in_air()),
            asyncio.create_task(self._sub_landed_state()),
            asyncio.create_task(self._sub_battery()),
            asyncio.create_task(self._sub_attitude_euler()),
            asyncio.create_task(self._sub_heading()),
            asyncio.create_task(self._sub_position_velocity_ned()),
            asyncio.create_task(self._sub_altitude()),
            asyncio.create_task(self._sub_odometry()),
            asyncio.create_task(self._sub_health()),
            asyncio.create_task(self._sub_status_text()),
        ]

    # --- Telemetry Subscribers ---

    async def _sub_armed(self):
        try:
            async for armed in self.telemetry.subscribe_armed():
                self.state["status"]["armed"] = armed
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_armed stopped: {e}")

    async def _sub_flight_mode(self):
        try:
            async for fm in self.telemetry.subscribe_flight_mode():
                self.state["status"]["flight_mode"] = fm.name if hasattr(fm, "name") else str(fm)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_flight_mode stopped: {e}")

    async def _sub_in_air(self):
        try:
            async for in_air in self.telemetry.subscribe_in_air():
                self.state["status"]["in_air"] = in_air
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_in_air stopped: {e}")

    async def _sub_landed_state(self):
        try:
            async for ls in self.telemetry.subscribe_landed_state():
                self.state["status"]["landed_state"] = ls.name if hasattr(ls, "name") else str(ls)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_landed_state stopped: {e}")

    async def _sub_battery(self):
        try:
            async for b in self.telemetry.subscribe_battery():
                self.state["battery"]["voltage_v"] = round(b.voltage_v, 2) if b.voltage_v is not None else None
                # remaining_percent in MAVSDK is typically 0.0 to 1.0 or 0 to 100
                if b.remaining_percent is not None:
                    pct = b.remaining_percent * 100.0 if b.remaining_percent <= 1.0 else b.remaining_percent
                    self.state["battery"]["remaining_percent"] = round(pct, 1)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_battery stopped: {e}")

    async def _sub_attitude_euler(self):
        try:
            async for att in self.telemetry.subscribe_attitude_euler():
                self.state["attitude"]["roll_deg"] = round(att.roll_deg, 2)
                self.state["attitude"]["pitch_deg"] = round(att.pitch_deg, 2)
                self.state["attitude"]["yaw_deg"] = round(att.yaw_deg, 2)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_attitude_euler stopped: {e}")

    async def _sub_heading(self):
        try:
            async for h in self.telemetry.subscribe_heading():
                self.state["heading"]["heading_deg"] = round(h.heading_deg, 2)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_heading stopped: {e}")

    async def _sub_position_velocity_ned(self):
        """Primary Localization for GPS-denied indoor UAVs."""
        try:
            async for pv in self.telemetry.subscribe_position_velocity_ned():
                pos = pv.position
                vel = pv.velocity
                if pos:
                    self.state["local_position_ned"]["north_m"] = round(pos.north_m, 3)
                    self.state["local_position_ned"]["east_m"] = round(pos.east_m, 3)
                    self.state["local_position_ned"]["down_m"] = round(pos.down_m, 3)
                if vel:
                    self.state["local_position_ned"]["vx_m_s"] = round(vel.north_m_s, 2)
                    self.state["local_position_ned"]["vy_m_s"] = round(vel.east_m_s, 2)
                    self.state["local_position_ned"]["vz_m_s"] = round(vel.down_m_s, 2)
                    speed = (vel.north_m_s**2 + vel.east_m_s**2)**0.5
                    self.state["local_position_ned"]["speed_m_s"] = round(speed, 2)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_position_velocity_ned stopped: {e}")

    async def _sub_altitude(self):
        try:
            async for alt in self.telemetry.subscribe_altitude():
                self.state["altitude"]["relative_altitude_m"] = round(alt.altitude_relative_m, 2)
                self.state["altitude"]["amsl_altitude_m"] = round(alt.altitude_amsl_m, 2)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_altitude stopped: {e}")

    async def _sub_odometry(self):
        try:
            async for odom in self.telemetry.subscribe_odometry():
                if odom.position_body:
                    self.state["odometry"]["x_m"] = round(odom.position_body.x_m, 3)
                    self.state["odometry"]["y_m"] = round(odom.position_body.y_m, 3)
                    self.state["odometry"]["z_m"] = round(odom.position_body.z_m, 3)
                if odom.velocity_body:
                    self.state["odometry"]["vx_m_s"] = round(odom.velocity_body.x_m_s, 2)
                    self.state["odometry"]["vy_m_s"] = round(odom.velocity_body.y_m_s, 2)
                    self.state["odometry"]["vz_m_s"] = round(odom.velocity_body.z_m_s, 2)
                if hasattr(odom, "frame_id"):
                    self.state["odometry"]["frame_id"] = str(odom.frame_id)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_odometry stopped: {e}")

    async def _sub_health(self):
        try:
            async for h in self.telemetry.subscribe_health():
                self.state["health"]["is_gyrometer_calibration_ok"] = bool(h.is_gyrometer_calibration_ok)
                self.state["health"]["is_accelerometer_calibration_ok"] = bool(h.is_accelerometer_calibration_ok)
                self.state["health"]["is_magnetometer_calibration_ok"] = bool(h.is_magnetometer_calibration_ok)
                self.state["health"]["is_local_position_ok"] = bool(h.is_local_position_ok)
                self.state["health"]["is_global_position_ok"] = bool(h.is_global_position_ok)
                self.state["health"]["is_armable"] = bool(h.is_armable)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_health stopped: {e}")

    async def _sub_status_text(self):
        try:
            async for st in self.telemetry.subscribe_status_text():
                msg = {
                    "time": asyncio.get_event_loop().time(),
                    "type": st.type.name if hasattr(st.type, "name") else str(st.type),
                    "text": st.text,
                }
                self.state["status_messages"].append(msg)
                # Keep last 50 messages
                if len(self.state["status_messages"]) > 50:
                    self.state["status_messages"].pop(0)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"subscribe_status_text stopped: {e}")

    # --- Drone Action Controls ---

    def _verify_action_ready(self):
        if not self.state["connection"]["connected"] or not self.action:
            raise RuntimeError("Drone not connected to PX4 SITL.")

    async def arm(self) -> Dict[str, Any]:
        """Arms the vehicle."""
        self._verify_action_ready()
        try:
            await self.action.arm()
            return {"success": True, "action": "arm", "message": "Drone armed successfully."}
        except ActionError as e:
            return {"success": False, "action": "arm", "message": f"Arm failed: {e.result.name}"}
        except Exception as e:
            return {"success": False, "action": "arm", "message": str(e)}

    async def disarm(self) -> Dict[str, Any]:
        """Disarms the vehicle."""
        self._verify_action_ready()
        try:
            await self.action.disarm()
            return {"success": True, "action": "disarm", "message": "Drone disarmed successfully."}
        except ActionError as e:
            return {"success": False, "action": "disarm", "message": f"Disarm failed: {e.result.name}"}
        except Exception as e:
            return {"success": False, "action": "disarm", "message": str(e)}

    async def takeoff(self, altitude_m: float = 2.0) -> Dict[str, Any]:
        """Takes off to specified altitude."""
        self._verify_action_ready()
        try:
            # Set target altitude before takeoff
            if altitude_m and altitude_m > 0.5:
                try:
                    await self.action.set_takeoff_altitude(float(altitude_m))
                except Exception:
                    pass
            await self.action.takeoff()
            return {"success": True, "action": "takeoff", "message": f"Takeoff initiated to {altitude_m}m."}
        except ActionError as e:
            return {"success": False, "action": "takeoff", "message": f"Takeoff failed: {e.result.name}"}
        except Exception as e:
            return {"success": False, "action": "takeoff", "message": str(e)}

    async def land(self) -> Dict[str, Any]:
        """Lands the vehicle."""
        self._verify_action_ready()
        try:
            await self.action.land()
            return {"success": True, "action": "land", "message": "Landing command accepted."}
        except ActionError as e:
            return {"success": False, "action": "land", "message": f"Land failed: {e.result.name}"}
        except Exception as e:
            return {"success": False, "action": "land", "message": str(e)}

    async def return_to_launch(self) -> Dict[str, Any]:
        """Commands return to launch."""
        self._verify_action_ready()
        try:
            await self.action.return_to_launch()
            return {"success": True, "action": "rtl", "message": "Return to launch commanded."}
        except ActionError as e:
            return {"success": False, "action": "rtl", "message": f"RTL failed: {e.result.name}"}
        except Exception as e:
            return {"success": False, "action": "rtl", "message": str(e)}

    async def hold(self) -> Dict[str, Any]:
        """Holds position / loiter."""
        self._verify_action_ready()
        try:
            await self.action.hold()
            return {"success": True, "action": "hold", "message": "Hold position commanded."}
        except ActionError as e:
            return {"success": False, "action": "hold", "message": f"Hold failed: {e.result.name}"}
        except Exception as e:
            return {"success": False, "action": "hold", "message": str(e)}

    # --- WebSocket Management ---

    def register_websocket(self, ws: WebSocket):
        self._active_websockets.add(ws)

    def unregister_websocket(self, ws: WebSocket):
        self._active_websockets.discard(ws)

    async def broadcast_state(self):
        """Sends the current telemetry snapshot to all connected WebSocket clients."""
        if not self._active_websockets:
            return
        dead = []
        for ws in self._active_websockets:
            try:
                await ws.send_json(self.state)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._active_websockets.discard(ws)
