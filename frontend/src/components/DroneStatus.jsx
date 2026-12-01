import { useEffect, useState } from "react";

function DroneStatus() {
  const [telemetry, setTelemetry] = useState(null);

  useEffect(() => {
    const socket = new WebSocket(
      "ws://127.0.0.1:8000/ws/telemetry"
    );

    socket.onopen = () => {
      console.log("WebSocket connected");
    };

    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      setTelemetry(data);
    };

    socket.onerror = (error) => {
      console.error("WebSocket error:", error);
    };

    socket.onclose = () => {
      console.log("WebSocket disconnected");
    };

    return () => {
      socket.close();
    };
  }, []);

  return (
    <section className="panel bottom-panel drone-status">
      <h2>DRONE OPERATIONS STATUS</h2>

      <div className="operation-item">
        <span className="yellow-dot"></span>

        <div>
          <strong>Mission Status</strong>

          <small>
            {telemetry
              ? `${telemetry.mission_progress}% mission completed`
              : "Connecting..."}
          </small>
        </div>
      </div>

      <div className="operation-item">
        <span className="blue-dot"></span>

        <div>
          <strong>Scout Drone</strong>

          <small>
            {telemetry
              ? `Altitude: ${telemetry.altitude} m | Speed: ${telemetry.speed} m/s`
              : "Connecting..."}
          </small>
        </div>
      </div>

      <div className="network">
        <strong>Network</strong>

        <div>
          <span></span>
          <span></span>
          <span></span>
          <span></span>
        </div>
      </div>
    </section>
  );
}

export default DroneStatus;