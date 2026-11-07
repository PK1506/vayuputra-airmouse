export default function LiveCamera({
  room,
  door,
  heading,
}) {
  return (
    <section className="panel camera-panel">

      <div className="panel-header">
        <div>
          <span className="panel-kicker">SENSOR 01</span>
          <h2>LIVE CAMERA</h2>
        </div>

        <span className="live-badge">
          ● LIVE
        </span>
      </div>

      <div className="camera-view">

        <div className="camera-grid" />

        <div className="camera-crosshair">
          <span />
          <span />
        </div>

        <div className="camera-label top-left">
          FPV / INDOOR SIMULATION
        </div>

        <div className="camera-label top-right">
          REC ●
        </div>

        <div className="camera-center">
          <div className="camera-drone">
            ▲
          </div>

          <div className="camera-room">
            {room || "ENTRY"}
          </div>
        </div>

        <div className="camera-info">
          <div>
            <span>ROOM</span>
            <strong>{room || "-"}</strong>
          </div>

          <div>
            <span>DOOR</span>
            <strong>{door || "-"}</strong>
          </div>

          <div>
            <span>HDG</span>
            <strong>{Math.round(heading)}°</strong>
          </div>
        </div>

        <div className="door-detection">
          <span>DOOR DETECTION</span>
          <strong>
            {door || "SEARCHING"}
          </strong>
        </div>

      </div>

      <div className="camera-footer">
        GPS-DENIED NAVIGATION
      </div>

    </section>
  );
}