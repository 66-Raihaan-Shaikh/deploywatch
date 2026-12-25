from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


class ResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    service_id: int
    checked_at: datetime
    outcome: Literal["success", "failure", "policy_blocked", "internal_error"]
    http_status_code: int | None
    response_time_ms: float | None
    error_category: str | None
    error_description: str | None
    trigger_type: Literal["manual", "scheduled"]
    config_revision: int
    is_current_configuration: bool | None = None

    @field_validator("checked_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class ResultList(BaseModel):
    items: list[ResultResponse]
    total: int
    limit: int
    offset: int


class ObservationSummary(BaseModel):
    window_hours: int
    total_checks: int
    successful_checks: int
    failed_checks: int
    observed_uptime_percent: float | None
    average_response_time_ms: float | None
    latest_check: ResultResponse | None


class AggregateSummary(ObservationSummary):
    total_services: int
    active_services: int
    paused_services: int
    up_services: int
    down_services: int
    unknown_services: int
    stale_services: int


class SchedulerStatus(BaseModel):
    state: Literal["disabled", "running", "degraded"]
    monitoring_enabled: bool
    scheduler_enabled: bool
    allowlist_configured: bool
    scheduler_running: bool
    last_successful_cycle: datetime | None
    last_error_category: str | None
    in_flight_checks: int
    max_concurrent_checks: int
    poll_seconds: int
    retention_days: int


class TimeBucket(BaseModel):
    start: datetime
    end: datetime
    successful_checks: int
    failed_checks: int
    policy_blocked_checks: int
    internal_error_checks: int
    average_response_time_ms: float | None


class TimeSeries(BaseModel):
    window_hours: int
    buckets: list[TimeBucket]


class RecentResult(ResultResponse):
    service_name: str
