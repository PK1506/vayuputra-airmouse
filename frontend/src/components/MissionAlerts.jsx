function MissionAlerts() {
  return (
    <section className="panel bottom-panel mission-alerts">
      <div className="alert-header">
        <h2>MISSION ALERTS</h2>

        <div>
          <button>Mark All Read</button>
          <button>Clear All</button>
        </div>
      </div>

      <div className="no-alerts">
        Loading alerts...
      </div>
    </section>
  );
}

export default MissionAlerts;