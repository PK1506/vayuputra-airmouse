import { useEffect, useMemo, useRef, useState } from "react";
import "./App.css";

const API = "http://127.0.0.1:8000";

const ROOMS = [
  { id: "R1", door: "D1", x: 23, y: 25, survivor: false },
  { id: "R2", door: "D2", x: 72, y: 25, survivor: false },
  { id: "R3", door: "D3", x: 25, y: 69, survivor: true },
  { id: "R4", door: "D4", x: 72, y: 69, survivor: false },
  { id: "R5", door: "D5", x: 48, y: 48, survivor: true },
];

const INITIAL_DRONE = {
  x: 49,
  y: 86,
  heading: 0,
};

const INITIAL_TELEMETRY = {
  connected: false,
  armed: false,
  flight_mode: "UNKNOWN",
  altitude: 0,
  ground_speed: 0,
  heading: 0,
  battery_percent: 100,
  voltage: 0,
  roll: 0,
  pitch: 0,
  x: 0,
  y: 0,
  z: 0,
 
};

function App() {
  const [telemetry, setTelemetry] = useState(INITIAL_TELEMETRY);
  const [telemetryStale, setTelemetryStale] = useState(false);
  const lastTelemetrySuccess = useRef(Date.now());

  const [missionState, setMissionState] = useState("READY");
  const [currentRoom, setCurrentRoom] = useState("-");
  const [currentDoor, setCurrentDoor] = useState("-");
  const [missionIndex, setMissionIndex] = useState(-1);

  const [drone, setDrone] = useState(INITIAL_DRONE);
  const [travelPath, setTravelPath] = useState([
    [49, 86],
  ]);

  const [detectedSurvivors, setDetectedSurvivors] = useState([]);

  // YOLOv11 AI detection state
  const [aiImage, setAiImage] = useState(null);
  const [aiPreview, setAiPreview] = useState("");
  const [aiDetections, setAiDetections] = useState([]);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState("");


  const [paused, setPaused] = useState(false);
  const [message, setMessage] = useState("SYSTEM READY");

  const missionTimer = useRef(null);

  const progress =
    missionIndex < 0
      ? 0
      : Math.min(100, Math.round((missionIndex / 15) * 100));

  /* ---------------------------------------------------------
     LIVE PX4 TELEMETRY
  --------------------------------------------------------- */

  async function fetchStatus() {
    try {
      const [mavResponse, rosResponse] = await Promise.all([
        fetch(`${API}/api/telemetry`),
        fetch(`${API}/api/ros2/telemetry`),
      ]);

      if (!mavResponse.ok) {
        throw new Error("MAVSDK telemetry unavailable");
      }

      const data = await mavResponse.json();
      lastTelemetrySuccess.current = Date.now();
      setTelemetryStale(false);

      let ros = null;
      if (rosResponse.ok) {
        ros = await rosResponse.json();
      }

      const position = ros?.local_position;
      const battery = ros?.battery;

      setTelemetry((prev) => ({
        ...prev,
        connected: data.connected ?? false,
        ros2_connected: ros?.connected ?? false,
        armed: data.armed ?? prev.armed,
        flight_mode: data.flight_mode ?? prev.flight_mode,

        altitude:
          data.altitude?.relative_altitude_m ??
          data.position?.relative_altitude_m ??
          prev.altitude,

        ground_speed:
          data.ground_speed_m_s ?? prev.ground_speed,

        heading:
          position?.heading_rad != null
            ? position.heading_rad * (180 / Math.PI)
            : data.attitude?.yaw_deg ?? prev.heading,

        battery_percent:
          battery?.remaining_percent ??
          data.battery?.remaining_percent ??
          prev.battery_percent,

        voltage:
          battery?.voltage_v ??
          data.battery?.voltage_v ??
          prev.voltage,

        x: position?.x ?? prev.x,
        y: position?.y ?? prev.y,
        z: position?.z ?? prev.z,

        roll: data.attitude?.roll_deg ?? prev.roll,
        pitch: data.attitude?.pitch_deg ?? prev.pitch,
      }));
    } catch (error) {
      console.error("Telemetry error:", error);
      setTelemetry((prev) => ({
        ...prev,
        connected: false,
      }));
    }
  }

  /* ---------------------------------------------------------
     YOLOv11 IMAGE DETECTION
  --------------------------------------------------------- */

  async function uploadAIImage(file) {
    if (!file || !file.type.startsWith("image/")) {
      setAiError("Please select a valid image.");
      return;
    }

    setAiImage(file);
    setAiPreview(URL.createObjectURL(file));
    setAiDetections([]);
    setAiError("");
    setAiLoading(true);

    try {
      const formData = new FormData();
      formData.append("file", file);

      const response = await fetch(`${API}/api/ai/detect`, {
        method: "POST",
        body: formData,
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "AI detection failed.");
      }

      setAiDetections(result.detections || []);
    } catch (error) {
      setAiError(error.message || "Unable to connect to YOLO backend.");
    } finally {
      setAiLoading(false);
    }
  }

  /* ---------------------------------------------------------
     TELEMETRY POLLING
  --------------------------------------------------------- */

  useEffect(() => {
    fetchStatus();

    const telemetryTimer = setInterval(() => {
      if (Date.now() - lastTelemetrySuccess.current > 5000) {
        setTelemetryStale(true);
      }
      fetchStatus();
    }, 1000);

    return () => {
      clearInterval(telemetryTimer);

      if (missionTimer.current) {
        clearInterval(missionTimer.current);
      }
    };
  }, []);

  /* ---------------------------------------------------------
     BACKEND COMMAND
  --------------------------------------------------------- */

  async function command(endpoint, body = null) {
    try {
      const options = {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
      };

      if (body) {
        options.body = JSON.stringify(body);
      }

      const response = await fetch(`${API}${endpoint}`, options);

      if (!response.ok) {
        throw new Error("Command failed");
      }

      return await response.json();
    } catch (error) {
      console.log(error);
      return null;
    }
  }

  async function armDrone() {
    setMessage("ARMING UAV...");
    await command("/api/action/arm");

    setTelemetry((prev) => ({
      ...prev,
      armed: true,
    }));

    setMessage("UAV ARMED");
  }

  async function disarmDrone() {
    await command("/api/action/disarm");

    setTelemetry((prev) => ({
      ...prev,
      armed: false,
    }));

    setMessage("UAV DISARMED");
  }

  async function takeoff() {
    setMessage("TAKEOFF INITIATED...");
    await command("/api/action/takeoff", {
      altitude: 2.5,
    });

    setMessage("TAKEOFF ACTIVE");
  }

  async function landDrone() {
    setMessage("LANDING...");
    await command("/api/action/land");
    setMessage("LAND COMMAND SENT");
  }

  async function rtl() {
    setMissionState("RTL");
    setMessage("RETURN TO LAUNCH");
    await command("/api/action/rtl");
  }

  async function holdDrone() {
    setMessage("HOLD / PAUSE");
    await command("/api/action/hold");
  }

  /* ---------------------------------------------------------
     SIMULATED MISSION
  --------------------------------------------------------- */

  const missionSteps = useMemo(
    () => [
      {
        type: "entry",
        label: "ENTRY POINT",
        x: 49,
        y: 86,
      },

      {
        type: "door",
        room: "R1",
        door: "D1",
        label: "D1",
        x: 37,
        y: 65,
      },

      {
        type: "room",
        room: "R1",
        door: "D1",
        label: "SCAN R1",
        x: 23,
        y: 25,
      },

      {
        type: "return",
        room: "R1",
        door: "D1",
        label: "RETURN D1",
        x: 37,
        y: 65,
      },

      {
        type: "door",
        room: "R2",
        door: "D2",
        label: "D2",
        x: 63,
        y: 65,
      },

      {
        type: "room",
        room: "R2",
        door: "D2",
        label: "SCAN R2",
        x: 72,
        y: 25,
      },

      {
        type: "return",
        room: "R2",
        door: "D2",
        label: "RETURN D2",
        x: 63,
        y: 65,
      },

      {
        type: "door",
        room: "R3",
        door: "D3",
        label: "D3",
        x: 37,
        y: 48,
      },

      {
        type: "room",
        room: "R3",
        door: "D3",
        label: "SCAN R3",
        x: 25,
        y: 69,
      },

      {
        type: "return",
        room: "R3",
        door: "D3",
        label: "RETURN D3",
        x: 37,
        y: 48,
      },

      {
        type: "door",
        room: "R4",
        door: "D4",
        label: "D4",
        x: 63,
        y: 48,
      },

      {
        type: "room",
        room: "R4",
        door: "D4",
        label: "SCAN R4",
        x: 72,
        y: 69,
      },

      {
        type: "return",
        room: "R4",
        door: "D4",
        label: "RETURN D4",
        x: 63,
        y: 48,
      },

      {
        type: "door",
        room: "R5",
        door: "D5",
        label: "D5",
        x: 49,
        y: 48,
      },

      {
        type: "room",
        room: "R5",
        door: "D5",
        label: "SCAN R5",
        x: 49,
        y: 38,
      },

      {
        type: "return",
        room: "R5",
        door: "D5",
        label: "RETURN D5",
        x: 49,
        y: 48,
      },

      {
        type: "exit",
        label: "EXIT",
        x: 49,
        y: 90,
      },
    ],
    []
  );

  function startMission() {
    if (missionTimer.current) {
      clearInterval(missionTimer.current);
    }

    setMissionState("IN_PROGRESS");
    setPaused(false);
    setMissionIndex(0);
    setDrone(INITIAL_DRONE);
    setTravelPath([[49, 86]]);
    setCurrentRoom("-");
    setCurrentDoor("-");
    setDetectedSurvivors([]);
    setMessage("MISSION STARTED");

    missionTimer.current = setInterval(() => {
      setPaused((currentPaused) => {
        if (currentPaused) {
          return currentPaused;
        }

        setMissionIndex((oldIndex) => {
          const next = oldIndex + 1;

          if (next >= missionSteps.length) {
            clearInterval(missionTimer.current);

            setMissionState("MISSION COMPLETE");
            setMessage("MISSION COMPLETE");
            setCurrentRoom("-");
            setCurrentDoor("-");

            return missionSteps.length - 1;
          }

          const step = missionSteps[next];

          setDrone({
            x: step.x,
            y: step.y,
            heading:
              next % 2 === 0
                ? 0
                : 180,
          });

          setTravelPath((path) => [
            ...path,
            [step.x, step.y],
          ]);

          if (step.room) {
            setCurrentRoom(step.room);
          }

          if (step.door) {
            setCurrentDoor(step.door);
          }

          if (step.type === "room") {
            setMessage(`SCANNING ${step.room}`);

            const roomData = ROOMS.find(
              (room) => room.id === step.room
            );

            if (roomData?.survivor) {
              setDetectedSurvivors((current) => {
                if (
                  current.some(
                    (item) => item.id === step.room.replace("R", "S")
                  )
                ) {
                  return current;
                }

                return [
                  ...current,
                  {
                    id: `S${step.room.replace("R", "")}`,
                    room: step.room,
                    x: roomData.x,
                    y: roomData.y,
                    confidence: 94.2,
                    timestamp: new Date().toLocaleTimeString(),
                  },
                ];
              });
            }
          }

          if (step.type === "return") {
            setMessage(`RETURN THROUGH ${step.door}`);
          }

          if (step.type === "door") {
            setMessage(`AT ${step.door}`);
          }

          if (step.type === "exit") {
            setMessage("EXIT POINT REACHED");
          }

          return next;
        });

        return currentPaused;
      });
    }, 1200);
  }

  function pauseMission() {
    setPaused(true);
    setMissionState("PAUSED");
    setMessage("MISSION PAUSED");
  }

  function resumeMission() {
    setPaused(false);
    setMissionState("IN_PROGRESS");
    setMessage("MISSION RESUMED");
  }

  function abortMission() {
    if (missionTimer.current) {
      clearInterval(missionTimer.current);
    }

    setMissionState("ABORTED");
    setPaused(false);
    setMessage("SAFETY ABORT");

    command("/api/action/hold");
  }

  function resetSimulation() {
    if (missionTimer.current) {
      clearInterval(missionTimer.current);
    }

    setMissionState("READY");
    setPaused(false);
    setMissionIndex(-1);
    setDrone(INITIAL_DRONE);
    setTravelPath([[49, 86]]);
    setCurrentRoom("-");
    setCurrentDoor("-");
    setDetectedSurvivors([]);
    setMessage("SYSTEM READY");
  }

  /* ---------------------------------------------------------
     MAP
  --------------------------------------------------------- */

  function MapPanel() {
    const path = travelPath
      .map(([x, y]) => `${x},${y}`)
      .join(" ");

    return (
      <section className="panel map-panel">
        <div className="panel-header">
          <div>
            <span className="live-dot cyan" />
            <strong>LIVE 2D OCCUPANCY MAP</strong>
          </div>

          <span className="map-source">
            SLAM / LOCAL GRID
          </span>
        </div>

        <div className="map-area">
          <svg
            viewBox="0 0 100 100"
            className="map-svg"
          >
            <defs>
              <pattern
                id="grid"
                width="4"
                height="4"
                patternUnits="userSpaceOnUse"
              >
                <path
                  d="M 4 0 L 0 0 0 4"
                  fill="none"
                  stroke="#172234"
                  strokeWidth=".25"
                />
              </pattern>
            </defs>

            <rect
              width="100"
              height="100"
              fill="url(#grid)"
            />

            {/* Building boundary */}
            <rect
              x="8"
              y="10"
              width="84"
              height="80"
              rx="2"
              className="building"
            />

            {/* Corridor */}
            <rect
              x="37"
              y="12"
              width="26"
              height="76"
              className="corridor"
            />

            {/* R1 */}
            <rect
              x="10"
              y="13"
              width="27"
              height="35"
              className="room-box"
            />

            {/* R2 */}
            <rect
              x="63"
              y="13"
              width="27"
              height="35"
              className="room-box"
            />

            {/* R3 */}
            <rect
              x="10"
              y="50"
              width="27"
              height="37"
              className="room-box"
            />

            {/* R4 */}
            <rect
              x="63"
              y="50"
              width="27"
              height="37"
              className="room-box"
            />

            {/* R5 */}
            <rect
              x="40"
              y="38"
              width="20"
              height="20"
              className="room-box"
            />

            {/* Obstacles */}
            <rect
              x="18"
              y="29"
              width="5"
              height="5"
              className="obstacle"
            />

            <rect
              x="77"
              y="30"
              width="5"
              height="5"
              className="obstacle"
            />

            <rect
              x="18"
              y="67"
              width="6"
              height="5"
              className="obstacle"
            />

            <rect
              x="75"
              y="68"
              width="5"
              height="6"
              className="obstacle"
            />

            {/* Doors */}
            <g className="door">
              <rect x="34" y="63" width="6" height="3" />
              <text x="36.8" y="61">D1</text>
            </g>

            <g className="door">
              <rect x="60" y="63" width="6" height="3" />
              <text x="62.5" y="61">D2</text>
            </g>

            <g className="door">
              <rect x="34" y="46" width="6" height="3" />
              <text x="36.5" y="44">D3</text>
            </g>

            <g className="door">
              <rect x="60" y="46" width="6" height="3" />
              <text x="62.5" y="44">D4</text>
            </g>

            <g className="door">
              <rect x="47" y="55" width="5" height="4" />
              <text x="48" y="54">D5</text>
            </g>

            {/* Planned route */}
            <polyline
              points="49,86 49,65 37,65 23,25 37,65 63,65 72,25 63,65 37,48 25,69 37,48 63,48 72,69 63,48 49,48 49,38 49,48 49,90"
              className="planned-path"
            />

            {/* Travelled path */}
            <polyline
              points={path}
              className="travelled-path"
            />

            {/* Room labels */}
            <text x="21" y="20" className="room-label">
              R1
            </text>

            <text x="74" y="20" className="room-label">
              R2
            </text>

            <text x="21" y="58" className="room-label">
              R3
            </text>

            <text x="74" y="58" className="room-label">
              R4
            </text>

            <text x="47" y="47" className="room-label">
              R5
            </text>

            {/* Survivors */}
            {detectedSurvivors.map((survivor) => (
              <g
                key={survivor.id}
                transform={`translate(${survivor.x},${survivor.y})`}
              >
                <circle
                  r="2.5"
                  className="survivor-marker"
                />
                <text
                  x="3"
                  y="1"
                  className="survivor-label"
                >
                  {survivor.id}
                </text>
              </g>
            ))}

            {/* Entry */}
            <g>
              <circle
                cx="49"
                cy="86"
                r="2"
                className="entry-marker"
              />
              <text
                x="52"
                y="87"
                className="map-text green"
              >
                ENTRY
              </text>
            </g>

            {/* Exit */}
            <g>
              <rect
                x="46"
                y="89"
                width="6"
                height="3"
                className="exit-marker"
              />
              <text
                x="53"
                y="92"
                className="map-text green"
              >
                EXIT
              </text>
            </g>

            {/* Drone */}
            <g
              transform={`translate(${drone.x},${drone.y}) rotate(${drone.heading})`}
            >
              <polygon
                points="0,-3 2,3 0,2 -2,3"
                className="drone-marker"
              />

              <line
                x1="0"
                y1="-3"
                x2="0"
                y2="-7"
                className="heading-line"
              />
            </g>
          </svg>

          <div className="map-legend">
            <span>
              <i className="legend unknown" />
              UNKNOWN
            </span>

            <span>
              <i className="legend free" />
              FREE
            </span>

            <span>
              <i className="legend wall" />
              WALL
            </span>

            <span>
              <i className="legend obstacle" />
              OBSTACLE
            </span>

            <span>
              <i className="legend survivor" />
              SURVIVOR
            </span>
          </div>

          <div className="map-coordinates">
            LOCAL X: {telemetry.x.toFixed(2)} m
            <br />
            LOCAL Y: {telemetry.y.toFixed(2)} m
          </div>
        </div>
      </section>
    );
  }

  /* ---------------------------------------------------------
     CAMERA
  --------------------------------------------------------- */

  function CameraPanel() {
    const scanning =
      missionState === "IN_PROGRESS" &&
      currentRoom !== "-";

    return (
      <section className="panel camera-panel">
        <div className="panel-header">
          <div>
            <span className="live-dot red" />
            <strong>LIVE CAMERA</strong>
          </div>

          <div className="camera-badges">
            <span>{aiPreview ? "YOLO AI" : "FPV"}</span>
            <span>{aiPreview ? "IMAGE TEST" : "SIMULATION"}</span>
          </div>
        </div>

        <div className="ai-upload-controls">
          <label className="ai-upload-button">
            {aiLoading ? "ANALYZING..." : "UPLOAD TEST IMAGE"}
            <input
              type="file"
              accept="image/*"
              hidden
              disabled={aiLoading}
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) uploadAIImage(file);
                event.target.value = "";
              }}
            />
          </label>

          {aiPreview && (
            <button
              type="button"
              className="ai-clear-button"
              onClick={() => {
                URL.revokeObjectURL(aiPreview);
                setAiPreview("");
                setAiImage(null);
                setAiDetections([]);
                setAiError("");
              }}
            >
              CLEAR IMAGE
            </button>
          )}
        </div>

        {aiError && (
          <div className="ai-error">{aiError}</div>
        )}

        <div className="camera-view">
          {aiPreview ? (
            <div className="ai-image-stage">
              <img
                src={aiPreview}
                alt="Uploaded image for YOLO person detection"
              />

              {aiDetections.map((detection, index) => {
                const imageWidth = detection.image_width;
                const imageHeight = detection.image_height;

                return (
                  <div
                    key={index}
                    className="ai-detection-box"
                    style={{
                      left: `${(detection.bbox.x1 / imageWidth) * 100}%`,
                      top: `${(detection.bbox.y1 / imageHeight) * 100}%`,
                      width: `${((detection.bbox.x2 - detection.bbox.x1) / imageWidth) * 100}%`,
                      height: `${((detection.bbox.y2 - detection.bbox.y1) / imageHeight) * 100}%`,
                    }}
                  >
                    <span>
                      PERSON {(detection.confidence * 100).toFixed(1)}%
                    </span>
                  </div>
                );
              })}
            </div>
          ) : (
            <>
              <div className="corridor-ceiling" />
              <div className="corridor-wall left-wall" />
              <div className="corridor-wall right-wall" />
              <div className="corridor-floor" />
              <div className="camera-grid" />

              <div className="door-frame door-one">
                <span>D1</span>
              </div>

              <div className="door-frame door-two">
                <span>D2</span>
              </div>

              <div className="camera-horizon" />

              <div className="camera-crosshair">
                <span />
                <span />
              </div>

              {detectedSurvivors.length > 0 && (
                <div className="target-box">
                  <span>
                    {detectedSurvivors[detectedSurvivors.length - 1].id}
                    {" "}
                    {detectedSurvivors[detectedSurvivors.length - 1].confidence}%
                  </span>
                </div>
              )}
            </>
          )}

          <div className="camera-status">
            <strong>
              {aiPreview
                ? `${aiDetections.length} PERSON(S) DETECTED`
                : scanning
                  ? `ROOM ${currentRoom} SCAN`
                  : "INDOOR FPV"}
            </strong>
            <small>
              {aiPreview ? "YOLOv11 IMAGE ANALYSIS" : "GPS-DENIED NAVIGATION"}
            </small>
          </div>

          <div className="camera-bottom">
            <span>{aiPreview ? "AI IMAGE" : "CAMERA SIMULATION"}</span>
            <span>{aiLoading ? "PROCESSING" : "YOLOv11"}</span>
            <span>{aiPreview ? `${aiDetections.length} DETECTIONS` : "30 FPS SIMULATED"}</span>
          </div>
        </div>
      </section>
    );
  }

  /* ---------------------------------------------------------
     SURVIVOR PANEL
  --------------------------------------------------------- */

  function SurvivorPanel() {
    return (
      <section className="panel survivor-panel">
        <div className="panel-header">
          <div>
            <span className="live-dot red" />
            <strong>
              SURVIVOR LOCALISATION
            </strong>
          </div>

          <span className="survivor-count">
            {detectedSurvivors.length} / 2 FOUND
          </span>
        </div>

        <div className="survivor-content">
          <div className="radar">
            <div className="radar-ring ring-one" />
            <div className="radar-ring ring-two" />
            <div className="radar-line" />
            <div className="radar-center" />

            {detectedSurvivors.map((survivor, index) => (
              <div
                key={survivor.id}
                className="radar-target"
                style={{
                  left: `${35 + index * 25}%`,
                  top: `${35 + index * 20}%`,
                }}
              >
                {survivor.id}
              </div>
            ))}
          </div>

          <div className="survivor-list">
            {detectedSurvivors.length === 0 ? (
              <div className="empty-survivor">
                <div className="scan-circle">
                  ◉
                </div>

                <strong>
                  NO SURVIVORS DETECTED
                </strong>

                <span>
                  CAMERA / AI SCAN ACTIVE
                </span>
              </div>
            ) : (
              detectedSurvivors.map((survivor) => (
                <div
                  className="survivor-card"
                  key={survivor.id}
                >
                  <div className="survivor-card-top">
                    <div>
                      <span className="survivor-icon">
                        ●
                      </span>

                      <strong>
                        {survivor.id}
                      </strong>
                    </div>

                    <span className="confirmed">
                      CONFIRMED
                    </span>
                  </div>

                  <div className="survivor-data">
                    <span>
                      ROOM
                      <b>{survivor.room}</b>
                    </span>

                    <span>
                      CONFIDENCE
                      <b>{survivor.confidence}%</b>
                    </span>

                    <span>
                      LOCAL X
                      <b>{survivor.x.toFixed(2)} m</b>
                    </span>

                    <span>
                      LOCAL Y
                      <b>{survivor.y.toFixed(2)} m</b>
                    </span>
                  </div>

                  <div className="detection-time">
                    DETECTED {survivor.timestamp}
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="mission-sequence">
            <div className="sequence-title">
              MISSION SEQUENCE
            </div>

            {[
              "ENTRY",
              "D1 → R1 → SCAN",
              "D1 RETURN",
              "D2 → R2 → SCAN",
              "D2 RETURN",
              "D3 → R3 → SCAN",
              "D3 RETURN",
              "D4 → R4 → SCAN",
              "D4 RETURN",
              "D5 → R5 → SCAN",
              "EXIT",
            ].map((step, index) => (
              <div
                className={`sequence-item ${
                  index ===
                  Math.min(
                    Math.max(missionIndex, 0),
                    10
                  )
                    ? "current"
                    : ""
                }`}
                key={step}
              >
                <span className="sequence-dot" />
                {step}
              </div>
            ))}
          </div>
        </div>
      </section>
    );
  }

  /* ---------------------------------------------------------
     ROOM STATUS
  --------------------------------------------------------- */

  function RoomStatus() {
    return (
      <div className="room-status">
        <div className="room-status-title">
          ROOM INSPECTION
        </div>

        <div className="room-grid">
          {ROOMS.map((room) => {
            const scanned =
              detectedSurvivors.some(
                (s) => s.room === room.id
              ) ||
              missionIndex >=
                missionSteps.findIndex(
                  (step) =>
                    step.room === room.id &&
                    step.type === "return"
                );

            const scanning =
              currentRoom === room.id &&
              missionState === "IN_PROGRESS";

            return (
              <div
                className={`room-item ${
                  scanned ? "scanned" : ""
                } ${scanning ? "scanning" : ""}`}
                key={room.id}
              >
                <strong>{room.id}</strong>

                <span>{room.door}</span>

                <em>
                  {scanning
                    ? "SCANNING"
                    : scanned
                    ? "SCANNED"
                    : "PENDING"}
                </em>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  /* ---------------------------------------------------------
     HEADER
  --------------------------------------------------------- */

  function TopBar() {
    return (
      <header className="topbar">
        <div className="brand">
          <div className="brand-symbol">
            ✦
          </div>

          <div>
            <h1>AIR MOUSE</h1>
            <span>VAYUPUTRA</span>
          </div>
        </div>

        <div className="mission-title">
          <strong>MISSION 02</strong>
          <span>
            GPS-DENIED INDOOR SEARCH & RESCUE
          </span>
        </div>

        <div className="top-status">
          {telemetryStale && (
            <div className="status-pill offline">
              <i />
              TELEMETRY STALE
            </div>
          )}
          <div
            className={`status-pill ${
              telemetry.connected
                ? "connected"
                : "offline"
            }`}
          >
            <i />
            {telemetry.connected
              ? "CONNECTED"
              : "OFFLINE"}
          </div>

          <div
            className={`status-pill ${
              telemetry.ros2_connected ? "connected" : "offline"
            }`}
          >
            <i />
            {telemetry.ros2_connected ? "ROS 2 CONNECTED" : "ROS 2 OFFLINE"}
          </div>

          <div className="status-pill autonomous">
            ◉ {telemetry.flight_mode|| "UNKNOWN"}
          </div>

          <div
            className={`status-pill ${
              telemetry.armed
                ? "armed"
                : "disarmed"
            }`}
          >
            {telemetry.armed
              ? "ARMED"
              : "DISARMED"}
          </div>

          <div className="battery-pill">
            <span>BATTERY</span>
            <strong>
              {Number(
                telemetry.battery_percent ?? 100
              ).toFixed(0)}
              %
            </strong>
          </div>
        </div>
      </header>
    );
  }

  /* ---------------------------------------------------------
     BOTTOM CONTROL BAR
  --------------------------------------------------------- */

  function BottomBar() {
    return (
      <footer className="bottom-section">
        <div className="telemetry-strip">
          <div>
            <span>ALTITUDE</span>
            <strong>
              {Number(
                telemetry.altitude
              ).toFixed(2)} m
            </strong>
          </div>

          <div>
            <span>GROUND SPEED</span>
            <strong>
              {Number(
                telemetry.ground_speed
              ).toFixed(2)} m/s
            </strong>
          </div>

          <div>
            <span>HEADING</span>
            <strong>
              {Number(
                telemetry.heading
              ).toFixed(0)}°
            </strong>
          </div>

          <div>
            <span>LOCAL X</span>
            <strong>
              {Number(
                telemetry.x
              ).toFixed(2)} m
            </strong>
          </div>

          <div>
            <span>LOCAL Y</span>
            <strong>
              {Number(
                telemetry.y
              ).toFixed(2)} m
            </strong>
          </div>

          <div>
            <span>GPS</span>
            <strong className="gps-denied">
              N/A
            </strong>
          </div>

          <div>
            <span>MISSION</span>
            <strong>
              {missionState}
            </strong>
          </div>
        </div>

        <div className="controls">
          {missionState === "READY" ||
          missionState === "ABORTED" ||
          missionState ===
            "MISSION COMPLETE" ? (
            <button
              className="control start"
              onClick={startMission}
            >
              ▶ START
            </button>
          ) : (
            <button
              className="control pause"
              onClick={
                paused
                  ? resumeMission
                  : pauseMission
              }
            >
              {paused
                ? "▶ RESUME"
                : "Ⅱ PAUSE"}
            </button>
          )}

          <button
            className="control arm"
            onClick={
              telemetry.armed
                ? disarmDrone
                : armDrone
            }
          >
            {telemetry.armed
              ? "DISARM"
              : "ARM"}
          </button>

          <button
            className="control takeoff"
            onClick={takeoff}
          >
            ↑ TAKEOFF
          </button>

          <button
            className="control rtl"
            onClick={rtl}
          >
            ↩ RTL
          </button>

          <button
            className="control land"
            onClick={landDrone}
          >
            ↓ LAND
          </button>

          <button
            className="control abort"
            onClick={abortMission}
          >
            ⚠ ABORT
          </button>

          <button
            className="control reset"
            onClick={resetSimulation}
          >
            ↻ RESET
          </button>
        </div>
      </footer>
    );
  }

  return (
    <main className="gcs">
      <TopBar />

      <div className="main-grid">
        <CameraPanel />
        <MapPanel />
        <SurvivorPanel />
      </div>

      <div className="middle-bar">
        <RoomStatus />

        <div className="mission-progress">
          <div className="progress-header">
            <span>
              {message}
            </span>

            <strong>
              {progress}%
            </strong>
          </div>

          <div className="progress-track">
            <div
              className="progress-fill"
              style={{
                width: `${progress}%`,
              }}
            />
          </div>
        </div>
      </div>

      <BottomBar />
    </main>
  );
}

export default App;
