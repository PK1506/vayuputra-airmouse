export default function MissionControls({
  mission,
  running,
  onStart,
  onAbort,
  onReset,
}) {
  const missionFinished =
    mission.state === "MISSION_COMPLETE";

  return (
    <section className="controls-bar">

      <div className="control-title">
        MISSION CONTROL
      </div>

      <button
        className="control-button primary"
        onClick={onStart}
        disabled={running || missionFinished}
      >
        ▶ START MISSION
      </button>

      <button
        className="control-button"
        disabled={!running}
      >
       Ⅱ PAUSE
      </button>

      <button
        className="control-button"
        disabled={running === false}
      >
        ▶ RESUME
      </button>

      <button
        className="control-button danger"
        onClick={onAbort}
        disabled={!running}
      >
        ■ ABORT
      </button>

      <button
        className="control-button"
        disabled
      >
        ↩ RETURN EXIT
      </button>

      <button
        className="control-button"
        onClick={onReset}
      >
        ↻ RESET
      </button>

    </section>
  );
}