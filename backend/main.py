import asyncio
import os
import tempfile

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from mavsdk import System
from ultralytics import YOLO
from ros2_bridge import ros2_bridge

app = FastAPI(
    title="AirMouse Vayuputra GCS Backend",
    version="1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

drone = System(mavsdk_server_address="127.0.0.1", port=50052)
drone_connected = False

# -------------------------------
# YOLOv11 AI MODEL
# -------------------------------

yolo_model = YOLO("yolo11n.pt")
print("YOLOv11 MODEL INITIALIZED")




# -------------------------------
# PX4 CONNECTION
# -------------------------------

async def connect_px4():
    global drone_connected

    print("Connecting to PX4 SITL...")

    try:
        await drone.connect()

        print("Waiting for PX4 connection...")

        async for state in drone.core.connection_state():
            drone_connected = state.is_connected

            if drone_connected:
                print("================================")
                print("PX4 CONNECTED")
                print("MAVSDK CONNECTED")
                print("MAVLink CONNECTION READY")
                print("================================")
                break

    except Exception as error:
        drone_connected = False
        print(f"PX4 connection error: {error}")

@app.on_event("startup")
async def startup_event():
    print("Starting ROS 2 bridge...")
    ros2_bridge.start()
    asyncio.create_task(connect_px4())
    print("VAYUPUTRA ROS 2 BRIDGE READY")

# -------------------------------
# HELPER
# -------------------------------

def check_connection():
    if not drone_connected:
        raise HTTPException(
            status_code=503,
            detail="PX4 SITL is not connected."
        )


# -------------------------------
# ROOT API
# -------------------------------

@app.get("/")
async def root():
    return {
        "system": "AirMouse Vayuputra GCS Backend",
        "status": "running",
        "phase": "Phase 1 - PX4 SITL + MAVSDK + FastAPI",
        "px4_connected": drone_connected
    }


# -------------------------------
# CONNECTION STATUS
# -------------------------------

@app.get("/api/status")
async def status():
    return {
        "px4_connected": drone_connected,
        "mavsdk": "connected" if drone_connected else "waiting",
        "mavlink": "connected" if drone_connected else "waiting"
    }


# -------------------------------
# ARM
# -------------------------------

@app.post("/api/action/arm")
async def arm_drone():
    check_connection()

    try:
        async for armed in drone.telemetry.armed():
            if armed:
                raise HTTPException(
                    status_code=409,
                    detail="Drone is already armed."
                )
            break

        await drone.action.arm()

        return {
            "success": True,
            "message": "Drone armed successfully."
        }

    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Arm failed: {error}"
        )


# -------------------------------
# DISARM
# -------------------------------

@app.post("/api/action/disarm")
async def disarm_drone():
    check_connection()

    try:
        await drone.action.disarm()

        return {
            "success": True,
            "message": "Drone disarmed successfully."
        }

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Disarm failed: {error}"
        )


# -------------------------------
# TAKEOFF
# -------------------------------

class TakeoffRequest(BaseModel):
    altitude: float = Field(default=2.0, gt=0, le=5.0)


@app.post("/api/action/takeoff")
async def takeoff_drone(request: TakeoffRequest):
    check_connection()

    try:
        async for armed in drone.telemetry.armed():
            if not armed:
                raise HTTPException(
                    status_code=409,
                    detail="Takeoff rejected: arm the drone first."
                )
            break

        async for in_air in drone.telemetry.in_air():
            if in_air:
                raise HTTPException(
                    status_code=409,
                    detail="Takeoff rejected: drone is already in the air."
                )
            break

        await drone.action.set_takeoff_altitude(request.altitude)
        await drone.action.takeoff()

        return {
            "success": True,
            "message": "Takeoff initiated.",
            "target_altitude_m": request.altitude
        }

    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Takeoff failed: {error}"
        )


# -------------------------------
# LAND
# -------------------------------

@app.post("/api/action/land")
async def land_drone():
    check_connection()

    try:
        await drone.action.land()

        return {
            "success": True,
            "message": "Landing initiated."
        }

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Landing failed: {error}"
        )


# -------------------------------
# RETURN TO LAUNCH
# -------------------------------

@app.post("/api/action/rtl")
async def return_to_launch():
    check_connection()

    try:
        await drone.action.return_to_launch()

        return {
            "success": True,
            "message": "Return to launch initiated."
        }

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"RTL failed: {error}"
        )


# -------------------------------
# HOLD POSITION
# -------------------------------

@app.post("/api/action/hold")
async def hold_drone():
    check_connection()

    try:
        await drone.action.hold()

        return {
            "success": True,
            "message": "Hold position command sent."
        }

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Hold failed: {error}"
        )

# -------------------------------
# LIVE DRONE TELEMETRY
# -------------------------------

async def read_telemetry_stream(stream, timeout=5):
    return await asyncio.wait_for(anext(stream), timeout=timeout)


@app.get("/api/telemetry")
async def get_telemetry():
    check_connection()

    try:
        position, battery, attitude, altitude, flight_mode, armed, in_air,velocity_ned = (
            await asyncio.gather(
                read_telemetry_stream(drone.telemetry.position()),
                read_telemetry_stream(drone.telemetry.battery()),
                read_telemetry_stream(drone.telemetry.attitude_euler()),
                read_telemetry_stream(drone.telemetry.altitude()),
                read_telemetry_stream(drone.telemetry.flight_mode()),
                read_telemetry_stream(drone.telemetry.armed()),
                read_telemetry_stream(drone.telemetry.in_air()),
                read_telemetry_stream(drone.telemetry.velocity_ned()),
            )
        )

        ground_speed = (
             velocity_ned.north_m_s ** 2 +
             velocity_ned.east_m_s ** 2
         ) ** 0.5

        return {
            "connected": drone_connected,
            "ground_speed_m_s": ground_speed,
            "position": {
                "latitude_deg": position.latitude_deg,
                "longitude_deg": position.longitude_deg,
                "absolute_altitude_m": position.absolute_altitude_m,
                "relative_altitude_m": position.relative_altitude_m,
            },
            "altitude": {
                "relative_altitude_m": altitude.altitude_relative_m,
                "absolute_altitude_m": altitude.altitude_amsl_m,
            },
            "battery": {
                "voltage_v": battery.voltage_v,
                "remaining_percent": battery.remaining_percent,
            },
            "attitude": {
                "roll_deg": attitude.roll_deg,
                "pitch_deg": attitude.pitch_deg,
                "yaw_deg": attitude.yaw_deg,
            },
            "flight_mode": str(flight_mode),
            "armed": armed,
            "in_air": in_air,
        }

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=f"Telemetry unavailable: {error}"
        )
@app.get("/api/ros2/telemetry")
async def get_ros2_telemetry():
    data = ros2_bridge.get_data()

    return {
        "source": "PX4 ROS 2 DDS",
        "connected": data["connected"],
        "vehicle_status": data["vehicle_status"],
        "battery": data["battery"],
        "local_position": data["local_position"],
    }


# -------------------------------
# YOLOv11 PERSON DETECTION API
# -------------------------------

@app.post("/api/ai/detect")
async def detect_person(file: UploadFile = File(...)):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload an image.")

    image_bytes = await file.read()

    if not image_bytes:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")

    if len(image_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image must be 10 MB or smaller.")

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as temp:
            temp.write(image_bytes)
            temp_path = temp.name

        results = yolo_model.predict(
            source=temp_path,
            classes=[0],
            conf=0.35,
            verbose=False
        )

        detections = []
        image_height, image_width = results[0].orig_shape

        for result in results:
            for box in result.boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                detections.append({
                    "class": "person",
                    "confidence": round(float(box.conf[0]), 4),
                    "bbox": {
                        "x1": round(x1, 2),
                        "y1": round(y1, 2),
                        "x2": round(x2, 2),
                        "y2": round(y2, 2)
                    }
                })

        return {
            "success": True,
            "model": "YOLOv11n",
            "source": "uploaded_image",
            "person_count": len(detections),
            "image_width": image_width,
            "image_height": image_height,
            "detections": [
                {
                    **detection,
                    "image_width": image_width,
                    "image_height": image_height
                }
                for detection in detections
            ]
        }

    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(status_code=500, detail=f"Detection failed: {error}")
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

