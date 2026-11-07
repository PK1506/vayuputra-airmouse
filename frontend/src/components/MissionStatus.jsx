export default function MissionStatus({
  mission,
}) {
  return (
    <section className="info-panel">

      <div className="section-title">
        MISSION STATUS
      </div>

      <div className="mission-state">
        <span>STATE</span>

        <strong>
          {mission.state}
        </strong>
      </div>

      <div className="task-block">
        <span>CURRENT TASK</span>

        <strong>
          {mission.currentTask}
        </strong>
      </div>

      <div className="task-block">
        <span>NEXT TASK</span>

        <strong>
          {mission.nextTask}
        </strong>
      </div>

      <div className="mission-message">
        {mission.message}
      </div>

    </section>
  );
}