from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.api.v1.services import SessionDependency, find_service
from app.models import MonitoringResult
from app.monitoring.queries import observation_summary, service_counts
from app.schemas.monitoring import AggregateSummary, ObservationSummary, ResultList, ResultResponse, SchedulerStatus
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
    find_service(session, service_id)
    total = session.scalar(select(func.count(MonitoringResult.id)).where(MonitoringResult.service_id == service_id))
    items = session.scalars(select(MonitoringResult).where(MonitoringResult.service_id == service_id)
                            .order_by(MonitoringResult.checked_at.desc(), MonitoringResult.id.desc()).offset(offset).limit(limit)).all()
    return ResultList(items=[ResultResponse.model_validate(item) for item in items], total=total or 0, limit=limit, offset=offset)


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
