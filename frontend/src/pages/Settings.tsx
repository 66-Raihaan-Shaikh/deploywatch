import { Activity, Database, ShieldCheck } from "lucide-react";
import { useOperations } from "../hooks/operations";
import { formatDate } from "../components/ui/StatusBadge";

export function Settings() {
  const { live, ready, scheduler, schedulerError, refresh } = useOperations();
  const connection = (value: string) => value === "checking" ? "Checking…" : value === "available" ? "Available" : "Unavailable";
  const yesNo = (value: boolean | undefined) => value === undefined ? "Unavailable" : value ? "Enabled" : "Disabled";
  return <><div className="page-heading"><div><div className="eyebrow">WORKSPACE CONFIGURATION</div><h1>Settings</h1><p>Read-only operational details for this instance.</p></div><button className="button secondary" onClick={refresh}>Refresh status</button></div>
    {schedulerError && <div className="error-banner" role="alert">Scheduler information is unavailable. Check the API connection.</div>}
    <div className="settings-grid"><section className="panel settings-panel"><div className="settings-title"><span className="settings-icon"><Database size={18} /></span><div><h2>Connectivity</h2><p>Live health of platform dependencies</p></div></div><dl><div><dt>Backend API</dt><dd>{connection(live)}</dd></div><div><dt>Database readiness</dt><dd>{connection(ready)}</dd></div></dl></section>
      <section className="panel settings-panel"><div className="settings-title"><span className="settings-icon"><Activity size={18} /></span><div><h2>Monitoring</h2><p>Current scheduler and execution settings</p></div></div><dl><div><dt>Outbound monitoring</dt><dd>{yesNo(scheduler?.monitoring_enabled)}</dd></div><div><dt>Scheduler configured</dt><dd>{yesNo(scheduler?.scheduler_enabled)}</dd></div><div><dt>Scheduler state</dt><dd className="capitalize">{scheduler?.state ?? "Unavailable"}</dd></div><div><dt>Scheduler running</dt><dd>{scheduler ? (scheduler.scheduler_running ? "Yes" : "No") : "Unavailable"}</dd></div><div><dt>Allowlist configured</dt><dd>{scheduler ? (scheduler.allowlist_configured ? "Yes" : "No") : "Unavailable"}</dd></div><div><dt>Maximum concurrent checks</dt><dd>{scheduler?.max_concurrent_checks ?? "—"}</dd></div><div><dt>Polling interval</dt><dd>{scheduler ? `${scheduler.poll_seconds} seconds` : "—"}</dd></div><div><dt>Result retention</dt><dd>{scheduler ? `${scheduler.retention_days} days` : "—"}</dd></div><div><dt>Last scheduler cycle</dt><dd>{scheduler ? formatDate(scheduler.last_successful_cycle) : "—"}</dd></div></dl></section>
      <div className="settings-note"><ShieldCheck size={19} /><div><strong>Controlled by your operator</strong><p>Outbound monitoring, the hostname allowlist, and scheduling are managed through environment configuration. This page does not expose or change those settings.</p></div></div></div></>;
}
