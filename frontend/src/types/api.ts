export type Environment = "production" | "staging" | "development" | "other";
export interface Incident { id: number; service_id: number; service_name: string; started_at: string; resolved_at: string | null; failure_reason: string | null; config_revision: number }
export interface DeploymentInput { service_id: number; version: string; environment: Environment; outcome: "success" | "failure" | "in_progress"; notes: string | null }
export interface Deployment extends DeploymentInput { id: number; service_name: string; created_at: string }
export interface EventOverview { active_incidents: number; open_incidents: Incident[]; recent_recoveries: Incident[]; recent_deployments: Deployment[] }
export type MonitoringStatus = "unknown" | "up" | "down" | "paused";

export interface ServiceInput {
  name: string;
  description: string | null;
  target_url: string;
  environment: Environment;
  check_interval_seconds: number;
  request_timeout_seconds: number;
  expected_status_code: number;
  is_active: boolean;
}

export interface Service extends ServiceInput {
  id: number;
  created_at: string;
  updated_at: string;
  monitoring_status: MonitoringStatus;
  monitoring_is_stale: boolean | null;
  latest_check_outcome: string | null;
  latest_check_is_current: boolean | null;
  last_checked_at: string | null;
  last_observed_at: string | null;
  last_response_time_ms: number | null;
  last_http_status_code: number | null;
  last_error_category: string | null;
}

export interface ServiceList { items: Service[]; total: number; limit: number; offset: number }
export interface Summary {
  window_hours: number;
  total_checks: number;
  successful_checks: number;
  failed_checks: number;
  observed_uptime_percent: number | null;
  average_response_time_ms: number | null;
  total_services: number;
  active_services: number;
  paused_services: number;
  up_services: number;
  down_services: number;
  unknown_services: number;
  stale_services: number;
}
export type Outcome = "success" | "failure" | "policy_blocked" | "internal_error";
export interface CheckResult {
  id: number; service_id: number; checked_at: string; outcome: Outcome;
  http_status_code: number | null; response_time_ms: number | null;
  error_category: string | null; error_description: string | null;
  trigger_type: "manual" | "scheduled"; config_revision: number; is_current_configuration: boolean | null;
}
export interface CheckList { items: CheckResult[]; total: number; limit: number; offset: number }
export interface ServiceSummary { window_hours: number; total_checks: number; successful_checks: number; failed_checks: number; observed_uptime_percent: number | null; average_response_time_ms: number | null; latest_check: CheckResult | null }
export interface TimeBucket { start: string; end: string; successful_checks: number; failed_checks: number; policy_blocked_checks: number; internal_error_checks: number; average_response_time_ms: number | null }
export interface TimeSeries { window_hours: number; buckets: TimeBucket[] }
export interface RecentResult extends CheckResult { service_name: string }
export interface SchedulerStatus {
  state: "disabled" | "running" | "degraded";
  monitoring_enabled: boolean;
  scheduler_enabled: boolean;
  scheduler_running: boolean;
  allowlist_configured: boolean;
  last_successful_cycle: string | null;
  last_error_category: string | null;
  in_flight_checks: number;
  max_concurrent_checks: number;
  poll_seconds: number;
  retention_days: number;
}
