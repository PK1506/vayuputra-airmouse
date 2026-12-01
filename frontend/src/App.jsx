import Header from "./components/Header";
import LiveVideo from "./components/LiveVideo";
import MissionMap from "./components/MissionMap";
import MissionControl from "./components/MissionControl";
import DroneStatus from "./components/DroneStatus";
import AdditionalControls from "./components/AdditionalControls";
import MissionSummary from "./components/MissionSummary";
import MissionAlerts from "./components/MissionAlerts";
import "./App.css";

function App() {
  return (
    <div>
      <Header />

      <main className="dashboard">

        <LiveVideo />

        <MissionMap />

        <MissionControl />

        <DroneStatus />


        <MissionSummary />

        <MissionAlerts />

      </main>
    </div>
  );
}

export default App;