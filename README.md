# VAYUPUTRA – GCS Telemetry Dashboard

## Project Overview
VAYUPUTRA Ground Control Station (GCS) is a React-based dashboard integrated with PX4 Software-in-the-Loop (SITL) through FastAPI and MAVSDK.

The dashboard displays UAV connection status, flight mode, battery information, altitude, and position.

## System Architecture

React Frontend → FastAPI Backend → MAVSDK → PX4 SITL

Telemetry flows from PX4 SITL through the backend to the React dashboard.

## Technologies Used
- Frontend: React, Vite, JavaScript, CSS
- Backend: Python, FastAPI
- UAV Communication: MAVSDK, MAVLink
- Simulation: PX4 SITL, Gazebo
- Robotics Middleware: ROS 2 Jazzy
- Integration: PX4 ROS 2 DDS Bridge

## Main Features
- PX4 SITL connection monitoring.
- Live UAV telemetry display.
- Battery and voltage monitoring.
- Altitude and position display.
- Flight mode and arming status.
- Arm, Disarm, Takeoff, Land, RTL and Hold API endpoints.
- Telemetry connection and stale-data indicators.
- ROS 2 telemetry integration.
- AI image-upload detection interface.

## Project Structure

```text
vayuputra-gcs/
├── backend/
│   ├── main.py
│   ├── drone_manager.py
│   └── ros2_bridge.py
├── frontend/
│   ├── src/
│   ├── package.json
│   └── vite.config.js
└── README.md
```

## Setup and Execution

### 1. Start PX4 SITL

Start the PX4 SITL simulation with Gazebo using:

```bash
make px4_sitl gz_x500
```

Run this command from your PX4-Autopilot directory.

### 2. Start Backend

```bash
cd ~/vayuputra-gcs/backend
python3 -m uvicorn main:app --reload
```

Backend runs at:

http://127.0.0.1:8000

### 3. Start Frontend

Open another terminal:

```bash
cd ~/vayuputra-gcs/frontend
npm run dev
```

Open the Vite URL displayed in the terminal, usually:

http://localhost:5173

## Backend API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | / | Backend information |
| GET | /api/status | Connection status |
| GET | /api/telemetry | UAV telemetry |
| GET | /api/ros2/telemetry | ROS 2 telemetry |
| POST | /api/action/arm | Arm UAV |
| POST | /api/action/disarm | Disarm UAV |
| POST | /api/action/takeoff | Take
