from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query, Request
from sqlalchemy import Integer, case, cast, func, select

from app.api.v1.services import SessionDependency, find_service
from app.models import MonitoredService, MonitoringResult
from app.monitoring.queries import observation_summary, service_counts
from app.schemas.monitoring import AggregateSummary, ObservationSummary, RecentResult, ResultList, ResultResponse, SchedulerStatus, TimeBucket, TimeSeries
from app.monitoring.execution import MAX_CONCURRENT_CHECKS

router = APIRouter(tags=["monitoring"])


@router.get("/monitoring/scheduler/status", response_model=SchedulerStatus)
def scheduler_status(request: Request):
    scheduler = request.app.state.scheduler
    executor = request.app.state.monitoring
    configured = scheduler.enabled and executor.enabled and bool(executor.allowed_hosts)
    state = "disabled" if not configured else "degraded" if scheduler.last_error_category or not scheduler.running else "running"
    return SchedulerStatus(state=state, monitoring_enabled=executor.enabled, scheduler_enabled=scheduler.enabled,
                           allowlist_configured=bool(executor.allowed_hosts), scheduler_running=scheduler.running,
                           last_successful_cycle=scheduler.last_successful_cycle, last_error_category=scheduler.last_error_category,
                           in_flight_checks=len(executor._in_flight), max_concurrent_checks=MAX_CONCURRENT_CHECKS,
                           poll_seconds=scheduler.poll_seconds, retention_days=scheduler.retention_days)


@router.post("/services/{service_id}/check", response_model=ResultResponse,
             responses={403: {"description": "Host not approved"}, 404: {"description": "Service not found"},
                        409: {"description": "Service paused or check already running"},
                        429: {"description": "Check capacity or rate limit reached"},
                        503: {"description": "Monitoring or database unavailable"}})
async def manual_check(service_id: int, request: Request):
    return await request.app.state.monitoring.check(service_id)


@router.get("/services/{service_id}/checks", response_model=ResultList)
def check_history(service_id: int, session: SessionDependency, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    service = find_service(session, service_id)
    total = session.scalar(select(func.count(MonitoringResult.id)).where(MonitoringResult.service_id == service_id))
    items = session.scalars(select(MonitoringResult).where(MonitoringResult.service_id == service_id)
                            .order_by(MonitoringResult.checked_at.desc(), MonitoringResult.id.desc()).offset(offset).limit(limit)).all()
    return ResultList(items=[ResultResponse.model_validate(item).model_copy(update={"is_current_configuration": item.config_revision == service.monitoring_revision}) for item in items], total=total or 0, limit=limit, offset=offset)


@router.get("/services/{service_id}/summary", response_model=ObservationSummary)
def service_summary(service_id: int, session: SessionDependency, hours: int = Query(24, ge=1, le=720)):
    find_service(session, service_id)
    return observation_summary(session, hours, service_id)


@router.get("/monitoring/summary", response_model=AggregateSummary)
def monitoring_summary(session: SessionDependency, hours: int = Query(24, ge=1, le=720)):
    summary = observation_summary(session, hours)
    total, active, paused, up, down, unknown, stale = service_counts(session)
    return AggregateSummary(**summary.model_dump(), total_services=total, active_services=active, paused_services=paused,
                            up_services=up, down_services=down, unknown_services=unknown, stale_services=stale)


@router.get("/monitoring/timeseries", response_model=TimeSeries)
def monitoring_timeseries(session: SessionDependency, hours: int = Query(24, ge=1, le=720), service_id: int | None = Query(None, ge=1)):
    if service_id is not None:
        find_service(session, service_id)
    now = datetime.now(timezone.utc)
    seconds = hours * 3600 // 48
    end_epoch = int(now.timestamp()) + 1
    start_epoch = end_epoch - hours * 3600
    start = datetime.fromtimestamp(start_epoch, timezone.utc)
    end = datetime.fromtimestamp(end_epoch, timezone.utc)
    epoch = (func.strftime("%s", func.substr(MonitoringResult.checked_at, 1, 19)) if session.bind.dialect.name == "sqlite"
             else func.extract("epoch", MonitoringResult.checked_at))
    position = ((cast(epoch, Integer) if session.bind.dialect.name == "sqlite" else epoch) - start_epoch) / seconds
    # PostgreSQL rounds numeric-to-integer casts; floor keeps the last bucket in range.
    bucket = cast(position if session.bind.dialect.name == "sqlite" else func.floor(position), Integer).label("bucket")
    eligible = MonitoringResult.outcome.in_(("success", "failure"))
    query = select(bucket, *[func.sum(case((MonitoringResult.outcome == outcome, 1), else_=0))
                             for outcome in ("success", "failure", "policy_blocked", "internal_error")],
                   func.avg(case((eligible, MonitoringResult.response_time_ms), else_=None))).where(
        MonitoringResult.checked_at >= start, MonitoringResult.checked_at < end, MonitoringResult.checked_at <= now)
    if service_id is not None:
        query = query.where(MonitoringResult.service_id == service_id)
    rows = {row[0]: row for row in session.execute(query.group_by(bucket)).all()}
    buckets = []
    for index in range(48):
        row = rows.get(index)
        bucket_start = start + timedelta(seconds=index * seconds)
        buckets.append(TimeBucket(start=bucket_start, end=bucket_start + timedelta(seconds=seconds),
                                  successful_checks=row[1] if row else 0, failed_checks=row[2] if row else 0,
                                  policy_blocked_checks=row[3] if row else 0, internal_error_checks=row[4] if row else 0,
                                  average_response_time_ms=float(row[5]) if row and row[5] is not None else None))
    return TimeSeries(window_hours=hours, buckets=buckets)


@router.get("/monitoring/recent", response_model=list[RecentResult])
def recent_monitoring(session: SessionDependency, limit: int = Query(10, ge=1, le=50)):
    rows = session.execute(select(MonitoringResult, MonitoredService.name, MonitoredService.monitoring_revision)
                           .join(MonitoredService).order_by(MonitoringResult.checked_at.desc(), MonitoringResult.id.desc())
                           .limit(limit)).all()
    return [RecentResult(**ResultResponse.model_validate(result).model_dump(exclude={"is_current_configuration"}),
                         service_name=name, is_current_configuration=result.config_revision == revision)
            for result, name, revision in rows]
