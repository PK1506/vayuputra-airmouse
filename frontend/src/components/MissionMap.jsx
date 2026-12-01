import { useEffect, useState } from "react";

import {
  MapContainer,
  TileLayer,
  Marker,
  Popup,
  Polyline,
  CircleMarker,
} from "react-leaflet";

import L from "leaflet";
import "leaflet/dist/leaflet.css";

// ========================================
// DRONE ICON
// ========================================

const droneIcon = L.divIcon({
  className: "custom-drone-icon",

  html: `
    <div class="drone-marker-real">
      🚁
    </div>
  `,

  iconSize: [42, 42],
  iconAnchor: [21, 21],
});

// ========================================
// MISSION WAYPOINTS
// ========================================

const waypoints = [
  [13.0825, 80.2705],
  [13.0828, 80.2709],
  [13.0831, 80.2712],
  [13.0834, 80.2708],
  [13.0830, 80.2702],
];

// ========================================
// MISSION MAP
// ========================================

function MissionMap() {
  // Start at waypoint 1
  const [dronePosition, setDronePosition] = useState(waypoints[0]);

  // Current waypoint number
  const [currentWaypoint, setCurrentWaypoint] = useState(1);

  // Mission progress
  const [progress, setProgress] = useState(0);

  // Travelled path
  const [travelledPath, setTravelledPath] = useState([
    waypoints[0],
  ]);

  // ========================================
  // DRONE SIMULATION
  // ========================================

  useEffect(() => {
    let waypointIndex = 0;
    let step = 0;

    const interval = setInterval(() => {
      // If mission completed, stop
      if (waypointIndex >= waypoints.length - 1) {
        clearInterval(interval);
        return;
      }

      const start = waypoints[waypointIndex];
      const end = waypoints[waypointIndex + 1];

      step += 1;

      // Move gradually toward next waypoint
      const totalSteps = 10;

      const lat =
        start[0] +
        ((end[0] - start[0]) * step) / totalSteps;

      const lon =
        start[1] +
        ((end[1] - start[1]) * step) / totalSteps;

      const newPosition = [lat, lon];

      setDronePosition(newPosition);

      // Draw travelled path
      setTravelledPath((previousPath) => [
        ...previousPath,
        newPosition,
      ]);

      // Calculate mission progress
      const totalSegments = waypoints.length - 1;

      const segmentProgress = step / totalSteps;

      const overallProgress =
        ((waypointIndex + segmentProgress) /
          totalSegments) *
        100;

      setProgress(Math.min(100, Math.round(overallProgress)));

      // Reached waypoint
      if (step >= totalSteps) {
        waypointIndex += 1;
        step = 0;

        setCurrentWaypoint(
          Math.min(waypointIndex + 1, waypoints.length)
        );
      }
    }, 1000);

    return () => clearInterval(interval);
  }, []);

  return (
    <section className="panel mission-map">

      {/* HEADER */}

      <div className="panel-header">

        <div>
          <h2>MISSION AREA OVERVIEW</h2>

          <span>
            AIRMOUSE • SIMULATION
          </span>
        </div>

        <div className="map-status">
          LIVE
        </div>

      </div>

      {/* MAP */}

      <div className="map-area">

        <MapContainer
          center={waypoints[0]}
          zoom={16}
          scrollWheelZoom={true}
          style={{
            width: "100%",
            height: "100%",
          }}
        >

          {/* OPEN STREET MAP */}

          <TileLayer
            attribution="&copy; OpenStreetMap contributors"
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {/* FULL MISSION ROUTE */}

          <Polyline
            positions={waypoints}
            pathOptions={{
              color: "#21c76b",
              weight: 3,
              opacity: 0.8,
              dashArray: "8 6",
            }}
          />

          {/* TRAVELLED PATH */}

          <Polyline
            positions={travelledPath}
            pathOptions={{
              color: "#00d9ff",
              weight: 4,
              opacity: 1,
            }}
          />

          {/* WAYPOINTS */}

          {waypoints.map((position, index) => (
            <CircleMarker
              key={`circle-${index}`}
              center={position}
              radius={9}
              pathOptions={{
                color: "#ffffff",
                fillColor: "#17232c",
                fillOpacity: 1,
                weight: 2,
              }}
            >
              <Popup>
                <strong>
                  Waypoint {index + 1}
                </strong>

                <br />

                Latitude: {position[0]}

                <br />

                Longitude: {position[1]}

                <br />

                Altitude: 15 m
              </Popup>
            </CircleMarker>
          ))}

          {/* WAYPOINT NUMBERS */}

          {waypoints.map((position, index) => (
            <Marker
              key={`number-${index}`}
              position={position}
              icon={L.divIcon({
                className: "waypoint-number",

                html: `
                  <div>
                    ${index + 1}
                  </div>
                `,

                iconSize: [22, 22],
                iconAnchor: [11, 11],
              })}
            />
          ))}

          {/* MOVING DRONE */}

          <Marker
            position={dronePosition}
            icon={droneIcon}
          >
            <Popup>

              <strong>
                AirMouse Drone
              </strong>

              <br />

              Status: Connected

              <br />

              Mode: Simulation

              <br />

              Current Waypoint: {currentWaypoint} / 5

              <br />

              Mission Progress: {progress}%

              <br />

              Altitude: 15 m

            </Popup>
          </Marker>

        </MapContainer>

      </div>

      {/* MAP FOOTER */}

      <div className="map-footer">

        <div>
          <span>MISSION</span>

          <strong>
            AIRMOUSE-01
          </strong>
        </div>

        <div>
          <span>WAYPOINT</span>

          <strong>
            {currentWaypoint} / 5
          </strong>
        </div>

        <div>
          <span>PROGRESS</span>

          <strong>
            {progress}%
          </strong>
        </div>

      </div>

    </section>
  );
}

export default MissionMap;