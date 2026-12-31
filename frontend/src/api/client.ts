import type { CheckList, CheckResult, RecentResult, SchedulerStatus, Service, ServiceInput, ServiceList, ServiceSummary, Summary, TimeSeries } from "../types/api";
import type { Deployment, DeploymentInput, EventOverview, Incident } from "../types/api";

export class ApiError extends Error {
  constructor(message: string, public status?: number, public fields: Record<string, string> = {}) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      ...init,
      headers: { ...(init.body ? { "Content-Type": "application/json" } : {}), ...init.headers },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("Unable to reach the API. Check your connection and try again.");
  }
  if (!response.ok) {
    const fields: Record<string, string> = {};
    let message = response.status === 503 ? "Monitoring, the API, or the database is unavailable. Check operator settings and try again." :
      response.status === 403 ? "This hostname is not approved by the operator." :
      response.status === 409 ? "The service is paused or a check is already running." :
      response.status === 429 ? "Check capacity or rate limit reached. Please try again shortly." :
      response.status === 404 ? "This service could not be found." : "The request could not be completed. Please try again.";
    if (response.status === 422) {
      message = "Please review the highlighted fields.";
      try {
        const data: unknown = await response.json();
        if (typeof data === "object" && data !== null && "detail" in data && Array.isArray(data.detail)) {
          for (const issue of data.detail) {
            if (typeof issue?.msg === "string" && Array.isArray(issue.loc)) {
              const key = issue.loc.at(-1);
              if (typeof key === "string" && key !== "body") fields[key] = issue.msg.replace(/^Value error, /, "");
              else message = issue.msg.replace(/^Value error, /, "");
            }
          }
        } else if (typeof data === "object" && data !== null && "detail" in data && typeof data.detail === "string") {
          message = data.detail;
        }
      } catch { /* Keep the safe fallback. */ }
    }
    throw new ApiError(message, response.status, fields);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  demo: (signal?: AbortSignal) => request<{ demo_mode: boolean }>("/demo", { signal }),
  eventOverview: (signal?: AbortSignal) => request<EventOverview>("/events/overview", { signal }),
  serviceDeployments: (id: number, signal?: AbortSignal) => request<Deployment[]>(`/deployments?limit=5&service_id=${id}`, { signal }),
  incidents: (offset: number, signal?: AbortSignal) => request<Incident[]>(`/incidents?limit=50&offset=${offset}`, { signal }),
  deployments: (offset: number, signal?: AbortSignal) => request<Deployment[]>(`/deployments?limit=50&offset=${offset}`, { signal }),
  createDeployment: (data: DeploymentInput) => request<Deployment>("/deployments", { method: "POST", body: JSON.stringify(data) }),
  live: (signal?: AbortSignal) => request<{ status: string }>("/health/live", { signal }),
  ready: (signal?: AbortSignal) => request<{ status: string; database: string }>("/health/ready", { signal }),
  scheduler: (signal?: AbortSignal) => request<SchedulerStatus>("/monitoring/scheduler/status", { signal }),
  summary: (signal?: AbortSignal, hours = 24) => request<Summary>(`/monitoring/summary?hours=${hours}`, { signal }),
  serviceSummary: (id: number, hours: number, signal?: AbortSignal) => request<ServiceSummary>(`/services/${id}/summary?hours=${hours}`, { signal }),
  checks: (id: number, offset: number, limit: number, signal?: AbortSignal) => request<CheckList>(`/services/${id}/checks?limit=${limit}&offset=${offset}`, { signal }),
  check: (id: number) => request<CheckResult>(`/services/${id}/check`, { method: "POST" }),
  timeseries: (hours: number, serviceId?: number, signal?: AbortSignal) => request<TimeSeries>(`/monitoring/timeseries?hours=${hours}${serviceId ? `&service_id=${serviceId}` : ""}`, { signal }),
  recent: (signal?: AbortSignal) => request<RecentResult[]>("/monitoring/recent?limit=10", { signal }),
  services: (params: URLSearchParams, signal?: AbortSignal) => request<ServiceList>(`/services?${params}`, { signal }),
  service: (id: number, signal?: AbortSignal) => request<Service>(`/services/${id}`, { signal }),
  createService: (data: ServiceInput) => request<Service>("/services", { method: "POST", body: JSON.stringify(data) }),
  updateService: (id: number, data: Partial<ServiceInput>) => request<Service>(`/services/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteService: (id: number) => request<void>(`/services/${id}`, { method: "DELETE" }),
};
