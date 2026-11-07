export default function SurvivorPanel({
  survivors,
}) {
  return (
    <section className="panel survivor-panel">

      <div className="panel-header">
        <div>
          <span className="panel-kicker">
            DETECTIONS
          </span>

          <h2>SURVIVOR LOCALISATION</h2>
        </div>

        <span className="detection-count">
          {survivors.length}
        </span>
      </div>

      {survivors.length === 0 ? (
        <div className="empty-state">

          <div className="empty-icon">
            ◎
          </div>

          <strong>
            NO SURVIVORS DETECTED
          </strong>

          <span>
            Detection data will appear here
          </span>

        </div>
      ) : (
        <div className="survivor-list">

          {survivors.map((survivor) => (
            <div
              className="survivor-card"
              key={survivor.id}
            >
              <div className="survivor-icon">
                !
              </div>

              <div className="survivor-info">
                <strong>
                  {survivor.id}
                </strong>

                <span>
                  ROOM {survivor.roomId}
                </span>

                <span>
                  CONFIDENCE {survivor.confidence}%
                </span>
              </div>

              <div className="tagged">
                TAGGED
              </div>
            </div>
          ))}

        </div>
      )}

    </section>
  );
}