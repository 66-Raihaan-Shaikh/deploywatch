export type Environment = "production" | "staging" | "development" | "other";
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
