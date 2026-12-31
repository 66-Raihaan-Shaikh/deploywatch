import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { useOperations } from "../hooks/operations";
import type { Deployment, DeploymentInput, Environment, Incident, Service } from "../types/api";

const date = (value: string) => new Date(value).toLocaleString();
const duration = (start: string, end: string | null) => {
  const minutes = Math.max(0, Math.floor(((end ? new Date(end).getTime() : Date.now()) - new Date(start).getTime()) / 60000));
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
};

export function Incidents() {
  const [items, setItems] = useState<Incident[]>([]);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError("");
    api.incidents(offset, controller.signal).then(setItems).catch((e: unknown) => {
      if (!controller.signal.aborted) setError(e instanceof ApiError ? e.message : "Could not load incidents.");
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [offset]);
  return <>
    <div className="page-heading"><div><div className="eyebrow">MONITORING</div><h1>Incidents</h1><p>Target failures and recoveries recorded by monitoring checks.</p></div></div>
    <section className="panel event-panel"><div className="panel-heading"><div><h2>Incident history</h2><p>Incidents begin on an eligible failed check and resolve after a successful check.</p></div></div>
      {error && <div className="error-banner" role="alert">{error}</div>}
      {loading ? <div className="state-message" role="status">Loading incidents…</div> : error ? <div className="state-message">History could not be loaded.</div> : !items.length ? <div className="empty-state"><h3>No incidents on this page</h3><p>No incident records are available here.</p></div> : <><p className="table-hint">Scroll horizontally to view all columns.</p><div className="table-scroll" tabIndex={0} role="region" aria-label="History table, scroll horizontally for more columns"><table className="service-table"><thead><tr><th>Service</th><th>Status</th><th>Started</th><th>Resolved</th><th>Duration</th><th>Reason</th></tr></thead><tbody>{items.map(item => <tr key={item.id}><td><Link className="text-link" to={`/services/${item.service_id}`}>{item.service_name}</Link></td><td><span className={`status-badge ${item.resolved_at ? "status-up" : "status-down"}`}>{item.resolved_at ? "Resolved" : "Open"}</span></td><td>{date(item.started_at)}</td><td>{item.resolved_at ? date(item.resolved_at) : "—"}</td><td>{duration(item.started_at, item.resolved_at)}{!item.resolved_at && " (at page load)"}</td><td>{item.failure_reason ?? "—"}</td></tr>)}</tbody></table></div></>}
      <div className="table-footer"><span>Newest first · 50 per page</span><div className="pagination"><button className="button subtle" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</button><button className="button subtle" disabled={items.length < 50 || loading} onClick={() => setOffset(offset + 50)}>Next</button></div></div>
    </section>
  </>;
}

export function Deployments() {
  const { demo } = useOperations();
  const [items, setItems] = useState<Deployment[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [listError, setListError] = useState(false);
  const [form, setForm] = useState<DeploymentInput>({service_id: 0, version: "", environment: "other", outcome: "success", notes: null});
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError(""); setListError(false);
    Promise.all([api.deployments(offset, controller.signal), api.services(new URLSearchParams({limit: "100", offset: "0"}), controller.signal)])
      .then(([records, inventory]) => { setItems(records); setServices(inventory.items); })
      .catch((e: unknown) => { if (!controller.signal.aborted) { setListError(true); setError(e instanceof ApiError ? e.message : "Could not load deployments."); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [offset, refresh]);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await api.createDeployment(form);
      setForm({...form, version: "", notes: null});
      setNotice("Deployment recorded."); setOffset(0); setRefresh(value => value + 1);
    } catch (e) { setError(e instanceof ApiError ? e.message : "Could not record deployment."); }
    finally { setBusy(false); }
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">RELEASES</div><h1>Deployments</h1><p>Record releases and review deployment history.</p></div></div>
    {error && <div className="error-banner" role="alert">{error}</div>}{notice && <div className="notice" role="status">{notice}</div>}
    <section className="panel event-panel"><div className="panel-heading"><div><h2>Record deployment</h2><p>Records are entered manually and do not perform a deployment.</p></div></div>
      <form className="form-body" onSubmit={event => void submit(event)}>
        <fieldset disabled={demo} className="demo-fieldset">
        <div className="form-grid"><label className="field">Service<select required value={form.service_id || ""} onChange={e => setForm({...form, service_id: Number(e.target.value)})}><option value="">Select a service</option>{services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
        <label className="field">Version or commit<input required maxLength={200} value={form.version} onChange={e => setForm({...form, version: e.target.value})} /></label>
        <label className="field">Environment<select value={form.environment} onChange={e => setForm({...form, environment: e.target.value as Environment})}>{["production", "staging", "development", "other"].map(v => <option key={v} value={v}>{v}</option>)}</select></label>
        <label className="field">Outcome<select value={form.outcome} onChange={e => setForm({...form, outcome: e.target.value as DeploymentInput["outcome"]})}><option value="success">Success</option><option value="failure">Failure</option><option value="in_progress">In progress</option></select></label></div>
        <label className="field">Notes (optional)<textarea maxLength={1000} value={form.notes ?? ""} onChange={e => setForm({...form, notes: e.target.value || null})} /></label>
        <div><button className="button primary" disabled={busy || loading || !services.length || !form.version.trim() || !form.service_id}>{busy ? "Recording…" : "Record deployment"}</button></div>
        {!loading && !services.length && <p className="muted">Add a service before recording a deployment.</p>}
        {services.length === 100 && <p className="muted">The selector shows the first 100 services.</p>}
        </fieldset>
      </form>
    </section>
    <section className="panel history-panel event-panel"><div className="panel-heading"><div><h2>Deployment history</h2><p>Manual records, newest first. Deployment timing does not imply incident causation.</p></div></div>
      {loading ? <div className="state-message" role="status">Loading deployments…</div> : listError ? <div className="state-message">History could not be loaded.</div> : !items.length ? <div className="empty-state"><h3>No deployments on this page</h3><p>Recorded releases appear here.</p></div> : <><p className="table-hint">Scroll horizontally to view all columns.</p><div className="table-scroll" tabIndex={0} role="region" aria-label="History table, scroll horizontally for more columns"><table className="service-table"><thead><tr><th>Service</th><th>Version</th><th>Environment</th><th>Outcome</th><th>Recorded</th><th>Notes</th></tr></thead><tbody>{items.map(item => <tr key={item.id}><td><Link className="text-link" to={`/services/${item.service_id}`}>{item.service_name}</Link></td><td>{item.version}</td><td>{item.environment}</td><td><span className={`status-badge ${item.outcome === "success" ? "status-up" : item.outcome === "failure" ? "status-down" : "status-stale"}`}>{item.outcome.replace("_", " ")}</span></td><td>{date(item.created_at)}</td><td className="event-notes">{item.notes || "—"}</td></tr>)}</tbody></table></div></>}
      <div className="table-footer"><span>Newest first · 50 per page</span><div className="pagination"><button className="button subtle" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</button><button className="button subtle" disabled={items.length < 50 || loading} onClick={() => setOffset(offset + 50)}>Next</button></div></div>
    </section>
  </>;
}
