function Header() {
  return (
    <header className="header">
      <div className="header-left">
        <div className="logo-icon">🚁</div>

        <div>
          <h1>AIR MOUSE</h1>
          <span>GROUND CONTROL STATION</span>
        </div>
      </div>

      <div className="header-status">
        <div className="status-item">
          <span className="status-dot"></span>
          OPERATIONAL
        </div>

        <div className="status-item">
          🛡️ SECURED
        </div>

        <div className="status-item">
          📶 CONNECTED
        </div>

        <div className="time">
          🕐 05:13:32
          <small>Monday, 07 September 
            2026</small>
        </div>
      </div>
    </header>
  );
}

export default Header;