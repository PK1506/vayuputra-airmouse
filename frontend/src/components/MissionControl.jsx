import { useEffect, useState } from "react";

function MissionControl() {
  const [telemetry, setTelemetry] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const socket = new WebSocket(
      "ws://127.0.0.1:8000/ws/telemetry"
    );

    socket.onopen = () => {
      console.log("MissionControl WebSocket connected");
    };

    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      setTelemetry(data);
    };

    socket.onerror = (error) => {
      console.error("MissionControl WebSocket error:", error);
    };

    socket.onclose = () => {
      console.log("MissionControl WebSocket disconnected");
    };

    return () => {
      socket.close();
    };
  }, []);

  const startMission = async () => {
    try {
      setLoading(true);

      const response = await fetch(
        "http://127.0.0.1:8000/mission/start",
        {
          method: "POST",
        }
      );

      const data = await response.json();

      console.log(data);
    } catch (error) {
      console.error("Start mission error:", error);
    } finally {
      setLoading(false);
    }
  };

  const abortMission = async () => {
    try {
      const response = await fetch(
        "http://127.0.0.1:8000/mission/abort",
        {
          method: "POST",
        }
      );

      const data = await response.json();

      console.log(data);
    } catch (error) {
      console.error("Abort mission error:", error);
    }
  };

  const progress = telemetry?.mission_progress ?? 0;

  const status = telemetry?.status ?? "Connecting...";

  return (
    <section className="panel mission-control">
      <div className="panel-header">
        <div>
          <h2>MISSION CONTROL</h2>
          <span>AIRMOUSE MISSION SYSTEM</span>
        </div>

        <div className="mission-status">
          {status.toUpperCase()}
        </div>
      </div>

      <div className="mission-content">

        <div className="mission-info">
          <span>MISSION ID</span>
          <strong>AIRMOUSE-01</strong>
        </div>

        <div className="mission-info">
          <span>MISSION TYPE</span>
          <strong>AUTONOMOUS NAVIGATION</strong>
        </div>

        <div className="mission-info">
          <span>WAYPOINTS</span>
          <strong>5</strong>
        </div>

        <div className="upload-box">
          <div>📁</div>
          <strong>UPLOAD KML</strong>
          <small>Import mission route</small>
        </div>

        <div className="progress-section">
          <div className="progress-title">
            <span>MISSION PROGRESS</span>
            <strong>{progress}%</strong>
          </div>

          <div className="progress-bar">
            <div
              className="progress-fill"
              style={{
                width: `${progress}%`,
              }}
            ></div>
          </div>
        </div>

        <div className="mission-buttons">

          <button
            className="start-button"
            onClick={startMission}
            disabled={loading}
          >
            ▶ START MISSION
          </button>

          <button
            className="abort-button"
            onClick={abortMission}
          >
            ■ ABORT MISSION
          </button>

        </div>

      </div>
    </section>
  );
}

export default MissionControl;