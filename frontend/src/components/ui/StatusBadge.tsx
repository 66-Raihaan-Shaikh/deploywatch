import type { Service } from "../../types/api";

export function StatusBadge({ service }: { service: Service }) {
  const status = service.monitoring_is_stale ? "stale" : service.monitoring_status;
  const labels = { up: "Operational", down: "Down", paused: "Paused", unknown: "Unknown", stale: "Stale observation" };
  return <span className={`status-badge status-${status}`}><span className="status-dot" aria-hidden="true" />{labels[status]}</span>;
}

export function formatDate(value: string | null): string {
  if (!value) return "Never";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Unavailable" : date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
