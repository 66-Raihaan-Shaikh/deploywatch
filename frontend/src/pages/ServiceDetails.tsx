import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { api, ApiError } from "../api/client";
import { Availability, ResponseChart, WindowSelect } from "../components/monitoring/Charts";
import { ServiceForm } from "../components/services/ServiceForm";
import { formatDate, StatusBadge } from "../components/ui/StatusBadge";
import { useOperations } from "../hooks/operations";
import type { CheckList, Service, ServiceSummary, TimeSeries } from "../types/api";

const PAGE_SIZE = 10;

export function ServiceDetails() {
  const id = Number(useParams().id);
  const [service, setService] = useState<Service | null>(null);
  const [summary, setSummary] = useState<ServiceSummary | null>(null);
  const [history, setHistory] = useState<CheckList | null>(null);
  const [series, setSeries] = useState<TimeSeries | null>(null);
  const [hours, setHours] = useState(24);
  const [offset, setOffset] = useState(0);
  const [version, setVersion] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [editing, setEditing] = useState(false);
  const { scheduler, changed } = useOperations();
  function reload() { setVersion((value) => value + 1); }
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError("");
    if (!Number.isSafeInteger(id) || id < 1) { setError("This service could not be found."); setLoading(false); return () => controller.abort(); }
    Promise.all([api.service(id, controller.signal), api.serviceSummary(id, hours, controller.signal), api.checks(id, offset, PAGE_SIZE, controller.signal), api.timeseries(hours, id, controller.signal)])
      .then(([nextService, nextSummary, nextHistory, nextSeries]) => { setService(nextService); setSummary(nextSummary); setHistory(nextHistory); setSeries(nextSeries); })
      .catch((issue: unknown) => { if (!controller.signal.aborted) { setService(null); setError(issue instanceof ApiError ? issue.message : "Unable to load service details."); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [id, hours, offset, version]);
  async function runCheck() {
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try { const result = await api.check(id); setNotice(`Check completed: ${result.outcome.replaceAll("_", " ")}${result.error_category ? ` (${result.error_category})` : ""}.`); setOffset(0); reload(); changed(); }
    catch (issue) { setError(issue instanceof ApiError ? issue.message : "The check could not be completed."); }
    finally { setBusy(false); }
  }
  async function toggle() {
    if (!service || busy) return;
    setBusy(true); setError(""); setNotice("");
    try { await api.updateService(id, { is_active: !service.is_active }); setNotice(service.is_active ? "Service paused." : "Service resumed."); reload(); changed(); }
    catch (issue) { setError(issue instanceof ApiError ? issue.message : "Unable to update this service."); }
    finally { setBusy(false); }
  }
  return <>
    <Link className="text-link detail-back" to="/services"><ArrowLeft size={15} /> All services</Link>
    {error && <div className="error-banner" role="alert">{error}</div>}{notice && <div className="notice" role="status">{notice}</div>}
    {loading && !service ? <div className="state-message" role="status">Loading service details…</div> : !service ? <div className="state-message">Service details are unavailable.</div> : <>
      <div className="page-heading service-detail-heading"><div className="service-identity"><div className="eyebrow">SERVICE DETAILS</div><h1>{service.name}</h1><p className="target-url">{service.target_url}</p><StatusBadge service={service} /></div><div className="heading-actions"><button className="button secondary" onClick={reload} disabled={loading}><RefreshCw size={15} /> Refresh</button><button className="button secondary" onClick={() => setEditing(true)}>Edit service</button><button className="button secondary" onClick={() => void toggle()} disabled={busy}>{service.is_active ? "Pause" : "Resume"}</button><button className="button primary" onClick={() => void runCheck()} disabled={busy || !service.is_active || scheduler?.monitoring_enabled === false}>{busy ? "Working…" : "Run check"}</button></div></div>
      {scheduler?.monitoring_enabled === false && <div className="notice">Outbound monitoring is disabled. An operator must enable it and approve this hostname before checks can run.</div>}
      {service.monitoring_is_stale && <div className="notice">Last-known state: {service.monitoring_status === "up" ? "operational" : "down"}. This observation is stale and does not confirm current availability.</div>}
      {!service.is_active && <div className="notice">This service is paused. Resume it before running a check.</div>}
      <div className="details-grid"><section className="panel detail-panel"><h2>Configuration</h2><dl><div><dt>Environment</dt><dd>{service.environment}</dd></div><div><dt>Description</dt><dd>{service.description || "—"}</dd></div><div><dt>Interval</dt><dd>{service.check_interval_seconds} seconds</dd></div><div><dt>Timeout</dt><dd>{service.request_timeout_seconds} seconds</dd></div><div><dt>Expected HTTP status</dt><dd>{service.expected_status_code}</dd></div><div><dt>Last checked</dt><dd>{formatDate(service.last_checked_at)}</dd></div></dl></section><section className="panel detail-panel"><h2>Observed checks</h2><p>Historical checks include earlier configurations; uptime is sampled, not continuous.</p><dl><div><dt>Observed uptime</dt><dd>{summary?.observed_uptime_percent == null ? "—" : `${summary.observed_uptime_percent.toFixed(1)}%`}</dd></div><div><dt>Average response</dt><dd>{summary?.average_response_time_ms == null ? "—" : `${summary.average_response_time_ms.toFixed(1)} ms`}</dd></div><div><dt>Completed checks</dt><dd>{summary?.total_checks ?? "—"}</dd></div><div><dt>Successful / failed</dt><dd>{summary ? `${summary.successful_checks} / ${summary.failed_checks}` : "—"}</dd></div></dl></section></div>
      <div className="detail-window"><WindowSelect value={hours} onChange={setHours} /></div>
      {series && <div className="monitoring-stack"><ResponseChart buckets={series.buckets} /><Availability buckets={series.buckets} /></div>}
      <section className="panel history-panel"><div className="panel-heading"><div><h2>Check history</h2><p>Newest first · all retained history, independent of selected window</p></div></div>{!history?.items.length ? <div className="state-message">No monitoring history yet.</div> : <><p className="table-hint">Scroll horizontally to view all history columns.</p><div className="table-scroll" tabIndex={0} role="region" aria-label="Check history, scroll horizontally for more columns"><table className="service-table"><thead><tr><th>CHECKED</th><th>OUTCOME</th><th>HTTP</th><th>RESPONSE</th><th>TRIGGER</th><th>CATEGORY</th><th>CONFIGURATION</th></tr></thead><tbody>{history.items.map((item) => <tr key={item.id}><td>{formatDate(item.checked_at)}</td><td>{item.outcome.replaceAll("_", " ")}</td><td>{item.http_status_code ?? "—"}</td><td>{item.response_time_ms == null ? "—" : `${item.response_time_ms.toFixed(1)} ms`}</td><td>{item.trigger_type}</td><td>{item.error_category ?? "—"}</td><td>{item.is_current_configuration ? "Current" : "Previous"} · rev {item.config_revision}</td></tr>)}</tbody></table></div></>}<div className="table-footer"><span>{history?.total ?? 0} checks</span><div className="pagination"><button className="button subtle" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Previous</button><button className="button subtle" disabled={!history || offset + PAGE_SIZE >= history.total || loading} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button></div></div></section>
      {editing && <ServiceForm service={service} onClose={() => setEditing(false)} onSaved={(message) => { setEditing(false); setNotice(message); reload(); changed(); }} />}
    </>}
  </>;
}
