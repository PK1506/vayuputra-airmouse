export default function TelemetryPanel({
  telemetry,
  currentRoom,
  currentDoor,
}) {
  return (
    <section className="info-panel">

      <div className="section-title">
        TELEMETRY
      </div>

      <div className="telemetry-grid">

        <Metric
          label="ALTITUDE"
          value={`${telemetry.altitude.toFixed(2)} m`}
        />

        <Metric
          label="SPEED"
          value={`${telemetry.speed.toFixed(2)} m/s`}
        />

        <Metric
          label="HEADING"
          value={`${Math.round(telemetry.heading)}°`}
        />

        <Metric
          label="BATTERY"
          value={`${Math.round(telemetry.battery)}%`}
        />

        <Metric
          label="POSITION X"
          value={telemetry.x.toFixed(2)}
        />

        <Metric
          label="POSITION Y"
          value={telemetry.y.toFixed(2)}
        />

        <Metric
          label="CURRENT ROOM"
          value={currentRoom || "-"}
        />

        <Metric
          label="CURRENT DOOR"
          value={currentDoor || "-"}
        />

      </div>

    </section>
  );
}

function Metric({ label, value }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}