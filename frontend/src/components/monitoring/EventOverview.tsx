import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import type { EventOverview as EventData } from "../../types/api";

export function EventOverview({ refresh }: { refresh: number }) {
  const [data, setData] = useState<EventData | null>(null);
  const [error, setError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setData(null); setError(false);
    api.eventOverview(controller.signal).then(setData).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [refresh]);
  return <div className="overview-grid event-overview">
    <section className="panel"><div className="panel-heading"><div><h2>Incident alerts</h2><p>Open incidents and latest recoveries</p></div><Link className="text-link" to="/incidents">All incidents</Link></div>
      {error ? <div className="state-message" role="alert">Incident information is unavailable.</div> : !data ? <div className="state-message" role="status">Loading incidents…</div> : <>
        <div className="insight-row"><span>Active incidents</span><strong>{data.active_incidents}</strong></div>
        {!data.open_incidents.length && !data.recent_recoveries.length ? <div className="state-message">No incidents or recoveries recorded.</div> : <ul className="recent-list">
          {data.open_incidents.map(item => <li key={item.id}><Link className="text-link" to={`/services/${item.service_id}`}>{item.service_name}</Link><span>Open · {new Date(item.started_at).toLocaleString()} · {item.failure_reason ?? "Failure"}</span></li>)}
          {data.recent_recoveries.map(item => <li key={item.id}><Link className="text-link" to={`/services/${item.service_id}`}>{item.service_name}</Link><span>Resolved · {new Date(item.resolved_at!).toLocaleString()}</span></li>)}
        </ul>}
      </>}
    </section>
    <section className="panel"><div className="panel-heading"><div><h2>Recent deployments</h2><p>Manually recorded releases</p></div><Link className="text-link" to="/deployments">All deployments</Link></div>
      {error ? <div className="state-message">Deployment information is unavailable.</div> : !data ? <div className="state-message" role="status">Loading deployments…</div> : !data.recent_deployments.length ? <div className="state-message">No deployments recorded.</div> : <ul className="recent-list">{data.recent_deployments.map(item => <li key={item.id}><Link className="text-link" to={`/services/${item.service_id}`}>{item.service_name}</Link><span>{item.version} · {item.environment} · {item.outcome.replace("_", " ")} · {new Date(item.created_at).toLocaleString()}</span></li>)}</ul>}
    </section>
  </div>;
}
