import { Header } from "./components/layout/Header";
import { useBackendHealth } from "./hooks/useBackendHealth";
import { useCatalog } from "./hooks/useCatalog";
import { useHashRoute } from "./hooks/useHashRoute";
import { useLiveSimulation } from "./hooks/useLiveSimulation";
import { AboutPage } from "./pages/AboutPage";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { LivePage } from "./pages/LivePage";

export function App() {
  const route = useHashRoute();
  const catalog = useCatalog();
  // The live connection stays open across tabs so no messages are missed.
  const live = useLiveSimulation();
  const health = useBackendHealth(live.socket.state);
  // An open WebSocket proves the backend is up even between health polls.
  const connected = health.reachable !== false || live.socket.state === "open";

  return (
    <div className="app">
      <Header route={route} health={health} socket={live.socket} />
      <main className="app-main">
        {route === "live" && <LivePage catalog={catalog} live={live} connected={connected} />}
        {route === "experiments" && <ExperimentsPage catalog={catalog} />}
        {route === "about" && <AboutPage catalog={catalog} />}
      </main>
      <footer className="app-footer">
        TrafficMind · B10 kontrol merkezi · veriler SUMO simülasyonundan ve kayıtlı deneylerden gelir
      </footer>
    </div>
  );
}
