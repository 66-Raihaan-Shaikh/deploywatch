import { useEffect, useState } from "react";

type ConnectionState = "checking" | "connected" | "unavailable";
const navigation = ["Overview", "Services", "Incidents", "Settings"];

function App() {
  const [connectionState, setConnectionState] = useState<ConnectionState>("checking");
  useEffect(() => {
    let active = true;
    async function checkBackend() {
      try {
        const response = await fetch("/api/v1/health/ready");
        if (active) setConnectionState(response.ok ? "connected" : "unavailable");
      } catch { if (active) setConnectionState("unavailable"); }
    }
    void checkBackend();
    const interval = window.setInterval(() => void checkBackend(), 30_000);
    return () => { active = false; window.clearInterval(interval); };
  }, []);
  const connectionLabel = { checking: "Checking API", connected: "API connected", unavailable: "API unavailable" }[connectionState];
  return <div className="app-shell">
    <aside className="sidebar"><a className="brand" href="#overview" aria-label="DeployWatch home"><span className="brand-mark">D</span>DeployWatch</a>
      <nav aria-label="Primary navigation">{navigation.map((item) => <a className={item === "Overview" ? "nav-item active" : "nav-item"} href={`#${item.toLowerCase()}`} key={item}>{item}</a>)}</nav>
      <div className="sidebar-footer">Day 1 foundation</div></aside>
    <main><header className="topbar"><div><p className="eyebrow">OPERATIONS WORKSPACE</p><h1>Service visibility, starting here.</h1></div><div className={`connection ${connectionState}`} role="status" aria-live="polite"><span />{connectionLabel}</div></header>
      <section className="intro" id="overview"><p className="eyebrow">OVERVIEW</p><h2>Your monitoring workspace is ready to configure.</h2><p>Add monitored services when service management is introduced. Availability, response-time history, alerts, and incidents will appear here once those capabilities are configured.</p></section>
      <section className="foundation-grid" aria-label="Foundation status">
        <article><span className="card-index">01</span><h3>Service registry</h3><p>The API is prepared to store service definitions with targets and check intervals.</p></article>
        <article><span className="card-index">02</span><h3>Operational checks</h3><p>The platform exposes live and readiness checks for dependable deployments.</p></article>
        <article><span className="card-index">03</span><h3>What’s next</h3><p>Monitoring, alerting, and incident workflows will be added as deliberate future milestones.</p></article>
      </section></main></div>;
}
export default App;
