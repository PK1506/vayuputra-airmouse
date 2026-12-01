from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import math

app = FastAPI(title="Drone GCS Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

waypoints = [
    [13.0825, 80.2705],
    [13.0828, 80.2709],
    [13.0831, 80.2712],
    [13.0834, 80.2708],
    [13.0830, 80.2702],
]

drone = {
    "latitude": waypoints[0][0],
    "longitude": waypoints[0][1],
    "altitude": 15.0,
    "speed": 0.0,
    "heading": 0.0,
    "battery": 100.0,
    "mission_progress": 0,
    "current_waypoint": 1,
    "status": "Standby",
}

simulation_running = False


def calculate_heading(lat1, lon1, lat2, lon2):
    lat1 = math.radians(lat1)
    lat2 = math.radians(lat2)

    lon_difference = math.radians(lon2 - lon1)

    x = math.sin(lon_difference) * math.cos(lat2)

    y = (
        math.cos(lat1) * math.sin(lat2)
        - math.sin(lat1)
        * math.cos(lat2)
        * math.cos(lon_difference)
    )

    heading = math.degrees(math.atan2(x, y))

    return (heading + 360) % 360


def reset_drone():

    drone["latitude"] = waypoints[0][0]
    drone["longitude"] = waypoints[0][1]
    drone["altitude"] = 15.0
    drone["speed"] = 0.0
    drone["heading"] = 0.0
    drone["battery"] = 100.0
    drone["mission_progress"] = 0
    drone["current_waypoint"] = 1
    drone["status"] = "Standby"


async def run_simulation():

    global simulation_running

    reset_drone()

    simulation_running = True

    for waypoint_index in range(len(waypoints) - 1):

        start = waypoints[waypoint_index]
        end = waypoints[waypoint_index + 1]

        drone["current_waypoint"] = waypoint_index + 1
        drone["status"] = "Flying"
        drone["speed"] = 5.0

        drone["heading"] = calculate_heading(
            start[0],
            start[1],
            end[0],
            end[1],
        )

        steps = 20

        for step in range(1, steps + 1):

            if not simulation_running:

                drone["speed"] = 0.0
                drone["status"] = "Aborted"

                return

            progress = step / steps

            drone["latitude"] = (
                start[0]
                + (end[0] - start[0]) * progress
            )

            drone["longitude"] = (
                start[1]
                + (end[1] - start[1]) * progress
            )

            overall_progress = (
                (waypoint_index + progress)
                / (len(waypoints) - 1)
            ) * 100

            drone["mission_progress"] = round(
                overall_progress
            )

            drone["battery"] = max(
                0,
                100 - (overall_progress * 0.15)
            )

            await asyncio.sleep(1)

    drone["current_waypoint"] = 5
    drone["mission_progress"] = 100
    drone["speed"] = 0.0
    drone["battery"] = 85.0
    drone["status"] = "Mission Complete"

    simulation_running = False


@app.post("/mission/start")
async def start_mission():

    global simulation_running

    if simulation_running:
        return {
            "message": "Mission already running"
        }

    asyncio.create_task(run_simulation())

    return {
        "message": "Mission started"
    }


@app.post("/mission/abort")
async def abort_mission():

    global simulation_running

    simulation_running = False

    drone["speed"] = 0.0
    drone["status"] = "Aborted"

    return {
        "message": "Mission aborted"
    }


@app.get("/telemetry")
async def telemetry():

    return drone


@app.websocket("/ws/telemetry")
async def telemetry_websocket(websocket: WebSocket):

    await websocket.accept()

    try:

        while True:

            await websocket.send_json(drone)

            await asyncio.sleep(1)

    except Exception:

        print("WebSocket client disconnected")


@app.get("/")
async def root():

    return {
        "message": "Drone GCS Backend is running"
    }
