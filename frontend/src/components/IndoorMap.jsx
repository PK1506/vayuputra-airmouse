import { mapData } from "../simulation/mapData";

export default function IndoorMap({
  telemetry,
  mission,
}) {
  const scaleX = (telemetry.x / mapData.building.width) * 100;
  const scaleY = (telemetry.y / mapData.building.height) * 100;

  return (
    <section className="panel map-panel">

      <div className="panel-header">
        <div>
          <span className="panel-kicker">
            GPS-DENIED NAVIGATION
          </span>

          <h2>2D INDOOR MAP</h2>
        </div>

        <span className="map-state">
          {mission.state}
        </span>
      </div>

      <div className="map-container">

        <div className="map-grid" />

        <div className="building">

          <div className="corridor-label">
            CENTRAL CORRIDOR
          </div>

          {mapData.rooms.map((room) => (
            <div
              key={room.id}
              className={`map-room ${
                mission.scannedRooms.includes(room.id)
                  ? "scanned"
                  : ""
              } ${
                mission.currentRoom === room.id
                  ? "active"
                  : ""
              }`}
              style={{
                left: `${room.x}%`,
                top: `${room.y}%`,
                width: `${room.width}%`,
                height: `${room.height}%`,
              }}
            >
              <strong>{room.id}</strong>

              <span>
                {room.entryDoor}
              </span>
            </div>
          ))}

          {mapData.obstacles.map((obstacle) => (
            <div
              key={obstacle.id}
              className="map-obstacle"
              style={{
                left: `${obstacle.x}%`,
                top: `${obstacle.y}%`,
                width: `${obstacle.width}%`,
                height: `${obstacle.height}%`,
              }}
            />
          ))}

          <div
            className="map-entry"
            style={{
              left: `${mapData.entry.x}%`,
              top: `${mapData.entry.y}%`,
            }}
          >
            <span>ENTRY</span>
          </div>

          <div
            className="map-exit"
            style={{
              left: `${mapData.exit.x}%`,
              top: `${mapData.exit.y}%`,
            }}
          >
            <span>EXIT</span>
          </div>

          <div
            className="drone-marker"
            style={{
              left: `${scaleX}%`,
              top: `${scaleY}%`,
              transform: `translate(-50%, -50%) rotate(${telemetry.heading}deg)`,
            }}
          >
            <div className="drone-arrow">
              ▲
            </div>

            <span>UAV</span>
          </div>

        </div>

        <div className="map-legend">

          <span>
            <i className="legend-drone" />
            DRONE
          </span>

          <span>
            <i className="legend-door" />
            DOOR
          </span>

          <span>
            <i className="legend-obstacle" />
            OBSTACLE
          </span>

          <span>
            <i className="legend-survivor" />
            SURVIVOR
          </span>

        </div>

      </div>

    </section>
  );
}