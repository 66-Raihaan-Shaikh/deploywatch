import { useEffect, useState } from "react";
import { Activity, AlertCircle, ArrowRight, Box, CheckCircle2, Gauge, Plus, RefreshCw, Server, TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { ServiceForm } from "../components/services/ServiceForm";
import { StatusBadge } from "../components/ui/StatusBadge";
import { ResponseChart, WindowSelect } from "../components/monitoring/Charts";
import { EventOverview } from "../components/monitoring/EventOverview";
import { useOperations } from "../hooks/operations";
import type { RecentResult, ServiceList, Summary, TimeSeries } from "../types/api";

export function Overview() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [services, setServices] = useState<ServiceList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [adding, setAdding] = useState(false);
  const [notice, setNotice] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [hours, setHours] = useState(24);
  const [series, setSeries] = useState<TimeSeries | null>(null);
  const [recent, setRecent] = useState<RecentResult[] | null>(null);
  const [chartError, setChartError] = useState("");
  const { scheduler, revision, changed, demo } = useOperations();
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError("");
    Promise.all([api.summary(controller.signal, hours), api.services(new URLSearchParams({ limit: "5", offset: "0" }), controller.signal)])
      .then(([nextSummary, nextServices]) => { setSummary(nextSummary); setServices(nextServices); })
      .catch((issue: unknown) => { if (!controller.signal.aborted) { setSummary(null); setServices(null); setError(issue instanceof ApiError ? issue.message : "Unable to load the overview."); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refreshKey, revision, hours]);
  useEffect(() => {
    const controller = new AbortController();
    setSeries(null); setRecent(null); setChartError("");
    Promise.all([api.timeseries(hours, undefined, controller.signal), api.recent(controller.signal)])
      .then(([nextSeries, nextRecent]) => { setSeries(nextSeries); setRecent(nextRecent); })
      .catch(() => { if (!controller.signal.aborted) setChartError("Monitoring history could not be loaded."); });
    return () => controller.abort();
  }, [hours, refreshKey, revision]);
  const metrics = [
    { label: "TOTAL SERVICES", value: summary?.total_services, icon: Server, detail: "Registered endpoints", className: "teal" },
    { label: "OPERATIONAL", value: summary?.up_services, icon: CheckCircle2, detail: "Last observed status", className: "green" },
    { label: "DOWN", value: summary?.down_services, icon: TriangleAlert, detail: "Last observed status", className: "red" },
    { label: "OBSERVED UPTIME", value: summary?.observed_uptime_percent == null ? null : `${summary.observed_uptime_percent.toFixed(1)}%`, icon: Gauge, detail: `Sampled checks · last ${hours}h`, className: "blue" },
  ];
  return <>
    <div className="page-heading"><div><div className="eyebrow">WORKSPACE OVERVIEW</div><h1>Overview</h1><p>A clear view of your services and monitoring activity.</p></div><div className="heading-actions"><button className="button secondary" onClick={() => setRefreshKey((value) => value + 1)} disabled={loading}><RefreshCw size={16} className={loading ? "spin" : ""} /> Refresh</button><button className="button primary" disabled={demo} onClick={() => setAdding(true)}><Plus size={17} /> Add service</button></div></div>
    {notice && <div className="notice" role="status">{notice}</div>}
    {error && <div className="error-banner" role="alert"><AlertCircle size={17} />{error}<button className="text-button" onClick={() => setRefreshKey((value) => value + 1)}>Try again</button></div>}
    {loading ? <div className="state-message overview-loading" role="status"><RefreshCw size={19} className="spin" /> Loading overview…</div> : <>
      <div className="section-heading"><div><h2>At a glance</h2><p>Current service inventory and last-known status; historical metrics use the selected window.</p></div><WindowSelect value={hours} onChange={setHours} /></div>
      <div className="metric-grid">{metrics.map(({ label, value, icon: Icon, detail, className }) => <article className="metric-card" key={label}><div className="metric-top"><span>{label}</span><span className={`metric-icon ${className}`}><Icon size={17} /></span></div><div className="metric-value">{value ?? "—"}</div><p>{detail}</p></article>)}</div>
      <div className="overview-grid"><section className="panel inventory-panel"><div className="panel-heading"><div><h2>Service inventory</h2><p>A snapshot of your registered endpoints</p></div><Link className="text-link" to="/services">View all <ArrowRight size={15} /></Link></div>
        {!services ? <div className="state-message">Service data is unavailable.</div> : !services.items.length ? <div className="empty-state compact"><span className="empty-icon"><Box size={22} /></span><h3>No services yet</h3><p>Add an endpoint to start building your service inventory.</p><button className="button secondary" disabled={demo} onClick={() => setAdding(true)}><Plus size={16} /> Add service</button></div> : <div className="inventory-list">{services.items.map((service) => <div className="inventory-row" key={service.id}><span className="service-icon">{service.name.charAt(0).toUpperCase()}</span><div className="inventory-name"><Link className="service-link" to={`/services/${service.id}`}><strong>{service.name}</strong></Link><span>{service.environment} · {service.check_interval_seconds}s interval</span></div><StatusBadge service={service} /></div>)}</div>}
      </section><aside className="overview-aside"><section className="panel signal-panel"><div className="panel-heading"><div><h2>Monitoring insights</h2><p>Based on available observations</p></div><Activity size={18} className="muted" /></div><div className="insight-row"><span>Average response time <small>Last {hours} hours</small></span><strong>{summary?.average_response_time_ms == null ? "—" : `${Math.round(summary.average_response_time_ms)} ms`}</strong></div><div className="insight-row"><span>Checks completed <small>Last {hours} hours</small></span><strong>{summary?.total_checks ?? "—"}</strong></div><div className="insight-row"><span>Stale observations <small>Last known status may be outdated</small></span><strong>{summary?.stale_services ?? "—"}</strong></div></section><section className="operator-card"><span className="operator-icon"><Activity size={18} /></span><div><strong>{scheduler?.state === "running" ? "Scheduler is running" : scheduler?.state === "degraded" ? "Scheduler needs attention" : scheduler ? "Monitoring is operator-controlled" : "Scheduler status unavailable"}</strong><p>{scheduler?.state === "running" ? "Approved active services can be checked automatically." : scheduler ? "Outbound checks and scheduling are configured by your operator." : "Check the API connection for current scheduler information."}</p><Link to="/settings">View operational settings <ArrowRight size={14} /></Link></div></section></aside></div>
      <div className="monitoring-stack"><div className="monitoring-counts">Paused: {summary?.paused_services ?? "—"} · Unknown: {summary?.unknown_services ?? "—"} · Stale: {summary?.stale_services ?? "—"}</div>{chartError ? <div className="error-banner" role="alert">{chartError}</div> : series ? <ResponseChart buckets={series.buckets} /> : <div className="state-message">Loading monitoring history…</div>}<section className="panel chart-panel"><div className="panel-heading"><div><h2>Recent activity</h2><p>Latest stored checks across services, independent of the selected window</p></div></div>{recent?.length ? <ul className="recent-list">{recent.map((item) => <li key={item.id}><Link className="text-link" to={`/services/${item.service_id}`}>{item.service_name}</Link><span>{item.outcome.replaceAll("_", " ")} · {new Date(item.checked_at).toLocaleString()}</span></li>)}</ul> : <div className="state-message">{chartError ? "Activity unavailable." : recent ? "No monitoring activity yet." : "Loading activity…"}</div>}</section></div>
      <EventOverview refresh={refreshKey + revision} />
      <p className="overview-footnote">Observed uptime is based on completed checks and does not represent continuous availability.</p>
    </>}
    {adding && <ServiceForm onClose={() => setAdding(false)} onSaved={(message) => { setAdding(false); setNotice(message); changed(); }} />}
  </>;
}
