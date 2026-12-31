import { useCallback, useEffect, useState } from "react";
import { AlertCircle, ArrowLeft, ArrowRight, Box, Plus, RefreshCw, Search, Trash2 } from "lucide-react";
import { api, ApiError } from "../api/client";
import { ServiceForm } from "../components/services/ServiceForm";
import { ServiceTable } from "../components/services/ServiceTable";
import { Dialog } from "../components/ui/Dialog";
import { useOperations } from "../hooks/operations";
import type { Service, ServiceList } from "../types/api";

const PAGE_SIZE = 10;
type Modal = { type: "create" } | { type: "edit"; service: Service } | { type: "delete"; service: Service } | null;

export function Services() {
  const [data, setData] = useState<ServiceList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [query, setQuery] = useState("");
  const [environment, setEnvironment] = useState("");
  const [active, setActive] = useState("");
  const [offset, setOffset] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const [modal, setModal] = useState<Modal>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [deleteError, setDeleteError] = useState("");
  const { changed, demo } = useOperations();
  const reload = useCallback(() => setRefreshKey((value) => value + 1), []);
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (environment) params.set("environment", environment);
    if (active) params.set("is_active", active);
    setLoading(true); setError("");
    api.services(params, controller.signal).then((result) => {
      if (offset > 0 && result.items.length === 0) { setOffset(Math.max(0, offset - PAGE_SIZE)); return; }
      setData(result);
    }).catch((issue: unknown) => { if (!controller.signal.aborted) { setData(null); setError(issue instanceof ApiError ? issue.message : "Unable to load services."); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [offset, environment, active, refreshKey]);
  const filtered = (data?.items ?? []).filter((item) => `${item.name} ${item.target_url}`.toLowerCase().includes(query.toLowerCase().trim()));
  async function edit(service: Service) {
    setBusyId(service.id); setError("");
    try { setModal({ type: "edit", service: await api.service(service.id) }); }
    catch (issue) { setError(issue instanceof ApiError ? issue.message : "Unable to load this service."); }
    finally { setBusyId(null); }
  }
  async function toggle(service: Service) {
    setBusyId(service.id); setError(""); setNotice("");
    try { await api.updateService(service.id, { is_active: !service.is_active }); setNotice(`${service.name} ${service.is_active ? "paused" : "resumed"}.`); reload(); changed(); }
    catch (issue) { setError(issue instanceof ApiError ? issue.message : "Unable to update the service."); }
    finally { setBusyId(null); }
  }
  async function remove(service: Service) {
    setBusyId(service.id); setDeleteError("");
    try { await api.deleteService(service.id); setModal(null); setNotice(`${service.name} deleted.`); reload(); changed(); }
    catch (issue) { setDeleteError(issue instanceof ApiError ? issue.message : "Unable to delete the service."); }
    finally { setBusyId(null); }
  }
  function saved(message: string) { setModal(null); setNotice(message); setOffset(0); reload(); changed(); }
  return <>
    <div className="page-heading"><div><div className="eyebrow">SERVICE MANAGEMENT</div><h1>Services</h1><p>Manage the endpoints you want to keep an eye on.</p></div><button className="button primary" disabled={demo} onClick={() => { setNotice(""); setModal({ type: "create" }); }}><Plus size={17} /> Add service</button></div>
    {notice && <div className="notice" role="status">{notice}</div>}
    {error && <div className="error-banner" role="alert"><AlertCircle size={17} />{error}<button className="text-button" onClick={reload}>Try again</button></div>}
    <section className="panel services-panel" aria-labelledby="services-title"><div className="panel-heading"><div><h2 id="services-title">Your services <span className="count-pill">{data?.total ?? "—"}</span></h2><p>Configuration and latest observed status</p></div><button className="button subtle" onClick={reload} disabled={loading}><RefreshCw size={15} className={loading ? "spin" : ""} /> Refresh</button></div>
      <div className="toolbar"><label className="search-box"><Search size={17} /><span className="sr-only">Search this page</span><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search this page…" /></label><div className="filters"><label><span className="sr-only">Environment filter</span><select value={environment} onChange={(e) => { setEnvironment(e.target.value); setOffset(0); }}><option value="">All environments</option><option value="production">Production</option><option value="staging">Staging</option><option value="development">Development</option><option value="other">Other</option></select></label><label><span className="sr-only">Active status filter</span><select value={active} onChange={(e) => { setActive(e.target.value); setOffset(0); }}><option value="">All states</option><option value="true">Active</option><option value="false">Paused</option></select></label></div></div>
      {loading ? <div className="state-message" role="status"><RefreshCw size={19} className="spin" /> Loading services…</div> : error && !data ? <div className="state-message">Services could not be loaded.</div> : !data?.items.length ? <div className="empty-state"><span className="empty-icon"><Box size={22} /></span><h3>{environment || active ? "No services match these filters" : "No services yet"}</h3><p>{environment || active ? "Try a different environment or state." : "Add your first endpoint to start building your service inventory."}</p>{!environment && !active && <button className="button secondary" disabled={demo} onClick={() => setModal({ type: "create" })}><Plus size={16} /> Add service</button>}</div> : !filtered.length ? <div className="state-message">No matches on this page. Try another search or page.</div> : <ServiceTable services={filtered} onEdit={(item) => void edit(item)} onToggle={(item) => void toggle(item)} onDelete={(item) => { setDeleteError(""); setModal({ type: "delete", service: item }); }} busyId={demo ? -1 : busyId} />}
      <div className="table-footer"><span>{data && data.total > 0 ? `${offset + 1}–${Math.min(offset + PAGE_SIZE, data.total)} of ${data.total} services` : "No services to show"} <span className="search-scope">· Search filters this page</span></span><div className="pagination"><button className="icon-button" aria-label="Previous page" disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}><ArrowLeft size={16} /></button><button className="icon-button" aria-label="Next page" disabled={!data || offset + PAGE_SIZE >= data.total || loading} onClick={() => setOffset(offset + PAGE_SIZE)}><ArrowRight size={16} /></button></div></div>
    </section>
    {modal?.type === "create" && <ServiceForm onClose={() => setModal(null)} onSaved={saved} />}
    {modal?.type === "edit" && <ServiceForm service={modal.service} onClose={() => setModal(null)} onSaved={saved} />}
    {modal?.type === "delete" && <Dialog title="Delete service?" onClose={() => setModal(null)} busy={busyId !== null}><div className="confirm-body"><span className="confirm-icon"><Trash2 size={20} /></span><p>Delete <strong>{modal.service.name}</strong>? This also permanently deletes its associated monitoring history, incidents, and deployments.</p>{deleteError && <div className="form-alert" role="alert"><AlertCircle size={16} />{deleteError}</div>}</div><div className="dialog-actions"><button className="button secondary" disabled={busyId !== null} onClick={() => setModal(null)}>Cancel</button><button className="button danger" disabled={busyId !== null} onClick={() => void remove(modal.service)}>{busyId !== null ? "Deleting…" : "Delete service"}</button></div></Dialog>}
  </>;
}
