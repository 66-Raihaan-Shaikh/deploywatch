import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { TimeBucket } from "../../types/api";

export const WINDOWS = [[1, "Last hour"], [6, "Last 6 hours"], [24, "Last 24 hours"], [168, "Last 7 days"], [720, "Last 30 days"]] as const;

export function WindowSelect({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  return <label className="window-select">Time window <select value={value} onChange={(event) => onChange(Number(event.target.value))}>{WINDOWS.map(([hours, label]) => <option key={hours} value={hours}>{label}</option>)}</select></label>;
}

export function ResponseChart({ buckets }: { buckets: TimeBucket[] }) {
  const count = buckets.filter((bucket) => bucket.average_response_time_ms !== null).length;
  return <section className="panel chart-panel" aria-labelledby="response-title"><div className="panel-heading"><div><h2 id="response-title">Response time</h2><p>Mean of measured eligible checks per time bucket · milliseconds</p></div></div>
    {!count ? <div className="state-message">No response-time measurements in this window.</div> : <><p className="sr-only" id="chart-description">Response time over the selected time window. Gaps indicate buckets without measurements. {count} buckets have data.</p><div className="chart-area" role="img" aria-labelledby="response-title chart-description"><ResponsiveContainer width="100%" height="100%"><LineChart data={buckets} margin={{ top: 10, right: 20, left: 0, bottom: 8 }}><CartesianGrid stroke="#263548" strokeDasharray="3 3" /><XAxis dataKey="start" minTickGap={45} tickFormatter={(value: string) => new Date(value).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })} tick={{ fill: "#94a3b8", fontSize: 11 }} /><YAxis width={56} tick={{ fill: "#94a3b8", fontSize: 11 }} unit=" ms" /><Tooltip labelFormatter={(value) => new Date(String(value)).toLocaleString()} formatter={(value) => [`${Number(value).toFixed(1)} ms`, "Average response"]} contentStyle={{ background: "#111827", border: "1px solid #334155" }} /><Line type="linear" dataKey="average_response_time_ms" stroke="#2dd4bf" strokeWidth={2} dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} /></LineChart></ResponsiveContainer></div>{count === 1 && <p className="chart-note">One measured bucket; the dot represents its average.</p>}<details className="measurement-details"><summary>View response-time measurements</summary><ul>{buckets.filter((bucket) => bucket.average_response_time_ms !== null).map((bucket) => <li key={bucket.start}>{new Date(bucket.start).toLocaleString()} – {new Date(bucket.end).toLocaleString()}: {bucket.average_response_time_ms?.toFixed(1)} ms average</li>)}</ul></details></>}
  </section>;
}

export function Availability({ buckets }: { buckets: TimeBucket[] }) {
  const total = buckets.reduce((sum, b) => sum + b.successful_checks + b.failed_checks + b.policy_blocked_checks + b.internal_error_checks, 0);
  return <section className="panel chart-panel" aria-labelledby="availability-title"><div className="panel-heading"><div><h2 id="availability-title">Availability observations</h2><p>Sampled checks, not continuous availability. Each block is a time bucket.</p></div></div>
    {!total ? <div className="state-message">No checks in this window.</div> : <><div className="availability-grid">{buckets.map((bucket) => {
      const label = `${new Date(bucket.start).toLocaleString()} – ${new Date(bucket.end).toLocaleString()}: ${bucket.successful_checks} successful, ${bucket.failed_checks} failed, ${bucket.policy_blocked_checks} policy blocked, ${bucket.internal_error_checks} internal errors`;
      const kind = bucket.failed_checks ? "failed" : bucket.policy_blocked_checks ? "blocked" : bucket.internal_error_checks ? "internal" : bucket.successful_checks ? "success" : "empty";
      return <span className={`availability-block ${kind}`} key={bucket.start} title={label} aria-label={label} role="img" />;
    })}</div><p className="chart-note">Blocks prioritize failure, policy block, internal error, then success; empty blocks mean no checks. Hover for all counts and timestamps.</p><div className="legend"><span><i className="success" /> Successful</span><span><i className="failed" /> Failed</span><span><i className="blocked" /> Policy blocked</span><span><i className="internal" /> Internal error</span><span><i className="empty" /> No checks</span></div><ul className="sr-only">{buckets.filter((b) => b.successful_checks + b.failed_checks + b.policy_blocked_checks + b.internal_error_checks > 0).map((b) => <li key={b.start}>{new Date(b.start).toLocaleString()}: {b.successful_checks} successful, {b.failed_checks} failed, {b.policy_blocked_checks} policy blocked, {b.internal_error_checks} internal errors</li>)}</ul></>}
  </section>;
}
