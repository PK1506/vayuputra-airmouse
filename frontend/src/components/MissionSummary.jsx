function MissionSummary() {
  return (
    <section className="panel bottom-panel mission-summary">
      <h2>MISSION SUMMARY</h2>

      <div className="summary-grid">
        <div>
          <span>〽 Active Drones</span>
          <strong>2</strong>
        </div>

        <div>
          <span>▣ Avg Battery</span>
          <strong>91%</strong>
        </div>

        <div>
          <span>⌖ Distance</span>
          <strong>16 km</strong>
        </div>

        <div>
          <span>◷ ETA</span>
          <strong>9 min</strong>
        </div>
      </div>
    </section>
  );
}

export default MissionSummary;