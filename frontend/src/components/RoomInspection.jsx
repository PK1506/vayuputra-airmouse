export default function RoomInspection({
  rooms,
  scannedRooms,
  currentRoom,
}) {
  const scanned = scannedRooms.length;
  const total = rooms.length;
  const percentage = total
    ? Math.round((scanned / total) * 100)
    : 0;

  return (
    <section className="info-panel">

      <div className="section-title">
        ROOM INSPECTION
      </div>

      <div className="room-list">

        {rooms.map((room) => {
          const isScanned =
            scannedRooms.includes(room.id);

          const isCurrent =
            currentRoom === room.id;

          return (
            <div
              className={`room-row ${
                isCurrent ? "current" : ""
              }`}
              key={room.id}
            >

              <div className="room-id">
                {room.id}
              </div>

              <div className="room-door">
                {room.entryDoor}
              </div>

              <div
                className={`room-state ${
                  isScanned
                    ? "complete"
                    : isCurrent
                    ? "scanning"
                    : ""
                }`}
              >
                {isScanned
                  ? "✓ SCANNED"
                  : isCurrent
                  ? "◉ SCANNING"
                  : "○ PENDING"}
              </div>

            </div>
          );
        })}

      </div>

      <div className="progress-summary">

        <div>
          <span>ROOMS SCANNED</span>
          <strong>
            {scanned} / {total}
          </strong>
        </div>

        <div className="progress-track">
          <div
            className="progress-fill"
            style={{
              width: `${percentage}%`,
            }}
          />
        </div>

        <strong className="progress-percent">
          {percentage}%
        </strong>

      </div>

    </section>
  );
}