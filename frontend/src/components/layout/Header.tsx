import type { BackendHealth } from "../../hooks/useBackendHealth";
import { ROUTE_HASH, type Route } from "../../hooks/useHashRoute";
import type { SocketInfo } from "../../hooks/useSimulationSocket";
import { API_BASE_URL } from "../../services/config";
import { Badge } from "../common/Badge";

const NAV: { route: Route; label: string }[] = [
  { route: "live", label: "Canlı Simülasyon" },
  { route: "experiments", label: "Deney Sonuçları" },
  { route: "about", label: "Proje Hakkında" },
];

interface Props {
  route: Route;
  health: BackendHealth;
  socket: SocketInfo;
}

export function Header({ route, health, socket }: Props) {
  const api =
    health.reachable === null ? (
      <Badge tone="muted" dot>API: kontrol ediliyor</Badge>
    ) : health.reachable ? (
      <Badge tone="ok" dot>API: bağlı</Badge>
    ) : (
      <Badge tone="danger" dot>API: ulaşılamıyor</Badge>
    );

  const live =
    socket.state === "open" ? (
      <Badge tone="ok" dot>Canlı akış: bağlı</Badge>
    ) : socket.state === "reconnecting" ? (
      <Badge tone="warn" dot>Canlı akış: yeniden bağlanıyor{socket.attempt > 0 ? ` (${socket.attempt})` : ""}</Badge>
    ) : socket.state === "connecting" ? (
      <Badge tone="muted" dot>Canlı akış: bağlanıyor</Badge>
    ) : (
      <Badge tone="danger" dot>Canlı akış: kapalı</Badge>
    );

  return (
    <header className="app-header">
      <div className="app-header__inner">
        <a className="brand" href={ROUTE_HASH.live}>
          <svg viewBox="0 0 32 32" className="brand__mark" aria-hidden="true">
            <rect x="9" y="3" width="14" height="26" rx="6" />
            <circle cx="16" cy="10" r="3" className="brand__r" />
            <circle cx="16" cy="16" r="3" className="brand__y" />
            <circle cx="16" cy="22" r="3" className="brand__g" />
          </svg>
          <span>
            <span className="brand__name">TrafficMind</span>
            <span className="brand__tag">İnsan merkezli trafik kontrol merkezi</span>
          </span>
        </a>
        <nav className="nav" aria-label="Ana bölümler">
          {NAV.map((item) => (
            <a key={item.route} href={ROUTE_HASH[item.route]} className={`nav__item ${route === item.route ? "is-active" : ""}`}
              aria-current={route === item.route ? "page" : undefined}>
              {item.label}
            </a>
          ))}
        </nav>
        <div className="conn" role="status" aria-live="polite"
          title={`Backend: ${API_BASE_URL}${health.health?.sumo_version ? ` · ${health.health.sumo_version}` : ""}`}>
          {api}
          {live}
          {socket.state === "reconnecting" && (
            <button type="button" className="btn btn--ghost btn--sm" onClick={socket.reconnectNow}>Şimdi bağlan</button>
          )}
        </div>
      </div>
    </header>
  );
}
