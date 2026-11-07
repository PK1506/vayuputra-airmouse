export default function TopBar({
  connected,
  armed,
  mode,
  battery,
}) {
  return (
    <header className="topbar">

      <div className="brand">
        <div className="brand-mark">✦</div>

        <div>
          <div className="brand-title">
            AIR MOUSE
          </div>

          <div className="brand-subtitle">
            VAYUPUTRA AUTONOMOUS UAV
          </div>
        </div>
      </div>

      <div className="mission-title">
        <span>MISSION 02</span>
        <strong>INDOOR SCAN & TAG</strong>
      </div>

      <div className="system-status">

        <div className={`status-chip ${connected ? "online" : "offline"}`}>
          <span className="status-dot" />
          {connected ? "CONNECTED" : "DISCONNECTED"}
        </div>

        <div className="status-chip">
          {mode}
        </div>

        <div className={`status-chip ${armed ? "armed" : ""}`}>
          {armed ? "ARMED" : "DISARMED"}
        </div>

        <div className="battery">
          <span>BAT</span>
          <strong>{Math.round(battery)}%</strong>
        </div>

      </div>

    </header>
  );
}