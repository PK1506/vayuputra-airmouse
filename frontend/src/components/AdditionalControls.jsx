function AdditionalControls() {
  return (
    <section className="panel bottom-panel additional-controls">
      <h2>ADDITIONAL CONTROLS</h2>

      <div className="control-buttons">
        <button>✈ MANUAL TAKEOFF</button>
        <button>⇧ MISSION UPLOAD</button>
      </div>

      <div className="control-row">
        <select>
          <option>Select Drone</option>
          <option>Scout Drone</option>
        </select>

        <textarea placeholder="Paste mission JSON here..."></textarea>
      </div>
    </section>
  );
}

export default AdditionalControls;