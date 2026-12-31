import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { api, ApiError } from "../api/client";
import { Availability, ResponseChart, WindowSelect } from "../components/monitoring/Charts";
import { ServiceForm } from "../components/services/ServiceForm";
import { formatDate, StatusBadge } from "../components/ui/StatusBadge";
import { useOperations } from "../hooks/operations";
import type { CheckList, Deployment, Service, ServiceSummary, TimeSeries } from "../types/api";

const PAGE_SIZE = 10;

export function ServiceDetails() {
  const id = Number(useParams().id);
  const [service, setService] = useState<Service | null>(null);
  const [summary, setSummary] = useState<ServiceSummary | null>(null);
  const [history, setHistory] = useState<CheckList | null>(null);
  const [series, setSeries] = useState<TimeSeries | null>(null);
  const [deployments, setDeployments] = useState<Deployment[] | null>(null);
  const [deploymentError, setDeploymentError] = useState(false);
  const [hours, setHours] = useState(24);
  const [offset, setOffset] = useState(0);
  const [version, setVersion] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(false);
  const [cooldown, setCooldown] = useState(false);
  const [noticeKind, setNoticeKind] = useState<"success" | "failure" | "warning">("success");
  const checkingRef = useRef(false);
  const cooldownTimer = useRef<number | null>(null);
  const mounted = useRef(true);
  const currentId = useRef(id);
  currentId.current = id;
  const [editing, setEditing] = useState(false);
  const { scheduler, changed, demo } = useOperations();
  function reload() { setVersion((value) => value + 1); }
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; if (cooldownTimer.current !== null) window.clearTimeout(cooldownTimer.current); }; }, []);
  useEffect(() => { setCooldown(false); setNotice(""); setService(null); if (cooldownTimer.current !== null) { window.clearTimeout(cooldownTimer.current); cooldownTimer.current = null; } }, [id]);
  useEffect(() => {
    const controller = new AbortController();
    setDeployments(null); setDeploymentError(false);
    if (Number.isSafeInteger(id) && id > 0) api.serviceDeployments(id, controller.signal).then(setDeployments).catch(() => { if (!controller.signal.aborted) setDeploymentError(true); });
    return () => controller.abort();
  }, [id, version]);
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
    if (busy || checkingRef.current || cooldown) return;
    checkingRef.current = true; setChecking(true); setBusy(true); setError(""); setNotice("");
    try {
      const result = await api.check(id);
      if (!mounted.current || currentId.current !== id) return;
      // The response has no expected-status snapshot; configuration may change during a check.
      const mismatch = result.error_category === "unexpected_status" && result.http_status_code != null
        ? ` Received HTTP ${result.http_status_code}; it did not match the expected status used for this check.` : "";
      const explanation = result.error_category === "timeout" ? " The request timed out." : result.error_category === "connection_error" ? " The connection failed." : result.outcome === "policy_blocked" ? " The target was blocked by network policy." : result.outcome === "internal_error" ? " The monitoring system could not complete the observation." : "";
      setNoticeKind(result.outcome === "success" ? "success" : result.outcome === "failure" ? "failure" : "warning");
      setNotice(`Check completed: ${result.outcome.replaceAll("_", " ")}${result.error_category ? ` (${result.error_category})` : ""}.${mismatch}${explanation}`);
      setCooldown(true);
      cooldownTimer.current = window.setTimeout(() => { setCooldown(false); cooldownTimer.current = null; }, 5000);
      setOffset(0); reload(); changed();
    }
    catch (issue) { if (mounted.current && currentId.current === id) setError(issue instanceof ApiError ? issue.message : "The check could not be completed."); }
    finally { checkingRef.current = false; if (mounted.current) { setChecking(false); setBusy(false); } }
  }
  async function toggle() {
    if (!service || busy) return;
    setBusy(true); setError(""); setNotice("");
    try { await api.updateService(id, { is_active: !service.is_active }); setNoticeKind("success"); setNotice(service.is_active ? "Service paused." : "Service resumed."); reload(); changed(); }
    catch (issue) { setError(issue instanceof ApiError ? issue.message : "Unable to update this service."); }
    finally { setBusy(false); }
  }
  return <>
    <Link className="text-link detail-back" to="/services"><ArrowLeft size={15} /> All services</Link>
    {error && <div className="error-banner" role="alert">{error}</div>}{notice && <div className={noticeKind === "success" ? "notice" : noticeKind === "failure" ? "error-banner" : "monitoring-warning"} role="status">{notice}</div>}
    {loading && !service ? <div className="state-message" role="status">Loading service details…</div> : !service ? <div className="state-message">Service details are unavailable.</div> : <>
      <div className="page-heading service-detail-heading"><div className="service-identity"><div className="eyebrow">SERVICE DETAILS</div><h1>{service.name}</h1><p className="target-url">{service.target_url}</p><StatusBadge service={service} /></div><div className="heading-actions"><button className="button secondary" onClick={reload} disabled={loading}><RefreshCw size={15} /> Refresh</button><button className="button secondary" disabled={demo} onClick={() => setEditing(true)}>Edit service</button><button className="button secondary" onClick={() => void toggle()} disabled={busy || demo}>{service.is_active ? "Pause" : "Resume"}</button><button className="button primary" onClick={() => void runCheck()} disabled={demo || busy || cooldown || !service.is_active || scheduler?.monitoring_enabled === false}>{checking ? "Running check…" : cooldown ? "Please wait…" : "Run check"}</button></div></div>
      {scheduler?.monitoring_enabled === false && <div className="monitoring-info" role="status"><span><strong>Outbound monitoring is disabled.</strong> An operator must enable it and approve this hostname before checks can run. <Link to="/settings">View monitoring settings</Link></span></div>}
      {service.monitoring_is_stale && <div className="monitoring-warning" role="status"><strong>Stale observation.</strong> Last-known state: {service.monitoring_status === "up" ? "operational" : "down"}. This observation does not confirm current availability.</div>}
      {!service.is_active && <div className="monitoring-info" role="status"><strong>This service is paused.</strong> Resume it before running a check.</div>}
      <div className="details-grid"><section className="panel detail-panel"><h2>Configuration</h2><dl><div><dt>Environment</dt><dd>{service.environment}</dd></div><div><dt>Description</dt><dd>{service.description || "—"}</dd></div><div><dt>Interval</dt><dd>{service.check_interval_seconds} seconds</dd></div><div><dt>Timeout</dt><dd>{service.request_timeout_seconds} seconds</dd></div><div><dt>Expected HTTP status</dt><dd>{service.expected_status_code}</dd></div><div><dt>Last checked</dt><dd>{formatDate(service.last_checked_at)}</dd></div></dl></section><section className="panel detail-panel"><h2>Observed checks</h2><p>Historical checks include earlier configurations; uptime is sampled, not continuous.</p><dl><div><dt>Observed uptime</dt><dd>{summary?.observed_uptime_percent == null ? "—" : `${summary.observed_uptime_percent.toFixed(1)}%`}</dd></div><div><dt>Average response</dt><dd>{summary?.average_response_time_ms == null ? "—" : `${summary.average_response_time_ms.toFixed(1)} ms`}</dd></div><div><dt>Completed checks</dt><dd>{summary?.total_checks ?? "—"}</dd></div><div><dt>Successful / failed</dt><dd>{summary ? `${summary.successful_checks} / ${summary.failed_checks}` : "—"}</dd></div></dl></section></div>
      <section className="panel history-panel"><div className="panel-heading"><div><h2>Recent deployments</h2><p>Manual records for this service; timing does not imply cause.</p></div><Link className="text-link" to="/deployments">All deployments</Link></div>
        {deploymentError ? <div className="state-message" role="alert">Deployments could not be loaded.</div> : !deployments ? <div className="state-message" role="status">Loading deployments…</div> : !deployments.length ? <div className="state-message">No deployments recorded for this service.</div> : <ul className="recent-list">{deployments.map(item => <li key={item.id}><strong>{item.version}</strong><span>{item.environment} · {item.outcome.replace("_", " ")} · {formatDate(item.created_at)}{item.notes ? ` · ${item.notes}` : ""}</span></li>)}</ul>}
      </section>
      <div className="detail-window"><WindowSelect value={hours} onChange={setHours} /></div>
      {series && <div className="monitoring-stack"><ResponseChart buckets={series.buckets} /><Availability buckets={series.buckets} /></div>}
      <section className="panel history-panel"><div className="panel-heading"><div><h2>Check history</h2><p>Newest first · all retained history, independent of selected window</p></div></div>{!history?.items.length ? <div className="state-message">No monitoring history yet.</div> : <><p className="table-hint">Scroll horizontally to view all history columns.</p><div className="table-scroll" tabIndex={0} role="region" aria-label="Check history, scroll horizontally for more columns"><table className="service-table"><thead><tr><th>CHECKED</th><th>OUTCOME</th><th>HTTP</th><th>RESPONSE</th><th>TRIGGER</th><th>CATEGORY</th><th>CONFIGURATION</th></tr></thead><tbody>{history.items.map((item) => <tr key={item.id}><td>{formatDate(item.checked_at)}</td><td>{item.outcome.replaceAll("_", " ")}</td><td>{item.http_status_code ?? "—"}</td><td>{item.response_time_ms == null ? "—" : `${item.response_time_ms.toFixed(1)} ms`}</td><td>{item.trigger_type}</td><td>{item.error_category ?? "—"}</td><td>{item.is_current_configuration ? "Current" : "Previous"} · rev {item.config_revision}</td></tr>)}</tbody></table></div></>}<div className="table-footer"><span>{history?.total ?? 0} checks</span><div className="pagination"><button className="button subtle" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Previous</button><button className="button subtle" disabled={!history || offset + PAGE_SIZE >= history.total || loading} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button></div></div></section>
      {editing && <ServiceForm service={service} onClose={() => setEditing(false)} onSaved={(message) => { setEditing(false); setNotice(message); reload(); changed(); }} />}
    </>}
  </>;
}
