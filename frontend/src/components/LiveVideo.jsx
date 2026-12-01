function LiveVideo() {
  return (
    <section className="panel live-video">
      <div className="panel-header">
        <div>
          <h2>LIVE VIDEO FEED</h2>
          <span>SCOUT DRONE • CAMERA 01</span>
        </div>

        <div className="live-indicator">
          <span></span>
          LIVE
        </div>
      </div>

      <div className="video-screen">
        <div className="camera-icon">📹</div>

        <div className="video-message">
          <strong>VIDEO FEED</strong>
          <small>Camera stream will appear here</small>
        </div>

        <div className="recording">
          ● REC
        </div>
      </div>

      <div className="video-footer">
        <span>Resolution: 1080p</span>
        <span>FPS: 30</span>
        <span>Camera: ON</span>
      </div>
    </section>
  );
}

export default LiveVideo;