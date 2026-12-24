from datetime import datetime, timedelta, timezone

from sqlalchemy import case, func, select

from app.models import MonitoredService, MonitoringResult
from app.schemas.monitoring import ObservationSummary, ResultResponse


def _ranked(eligible: bool = False):
    query = select(MonitoringResult.id.label("result_id"), MonitoringResult.service_id.label("service_id"),
                   func.row_number().over(partition_by=MonitoringResult.service_id,
                                          order_by=(MonitoringResult.checked_at.desc(), MonitoringResult.id.desc())).label("rank"))
    if eligible:
        query = query.join(MonitoredService, MonitoringResult.service_id == MonitoredService.id).where(
            MonitoringResult.config_revision == MonitoredService.monitoring_revision,
            MonitoringResult.outcome.in_(("success", "failure")),
        )
    return query.subquery()


def decorate_services(session, services):
    ids = [service.id for service in services]
    if not ids:
        return services
    latest_ranked = _ranked()
    latest = session.scalars(select(MonitoringResult).join(latest_ranked, MonitoringResult.id == latest_ranked.c.result_id)
                             .where(latest_ranked.c.rank == 1, latest_ranked.c.service_id.in_(ids))).all()
    valid_ranked = _ranked(eligible=True)
    valid = session.scalars(select(MonitoringResult).join(valid_ranked, MonitoringResult.id == valid_ranked.c.result_id)
                            .where(valid_ranked.c.rank == 1, valid_ranked.c.service_id.in_(ids))).all()
    latest_by_service = {item.service_id: item for item in latest}
    valid_by_service = {item.service_id: item for item in valid}
    for service in services:
        observation = valid_by_service.get(service.id)
        result = latest_by_service.get(service.id)
        service.monitoring_status = ("paused" if not service.is_active else
                                     "unknown" if observation is None else
                                     "up" if observation.outcome == "success" else "down")
        service.latest_check_outcome = result.outcome if result else None
        service.latest_check_is_current = result.config_revision == service.monitoring_revision if result else None
        service.last_checked_at = result.checked_at if result else None
        service.last_response_time_ms = result.response_time_ms if result else None
        service.last_http_status_code = result.http_status_code if result else None
        service.last_error_category = result.error_category if result else None
    return services


def observation_summary(session, hours: int, service_id: int | None = None):
    filters = [MonitoringResult.checked_at >= datetime.now(timezone.utc) - timedelta(hours=hours)]
    if service_id is not None:
        filters.append(MonitoringResult.service_id == service_id)
    eligible = MonitoringResult.outcome.in_(("success", "failure"))
    total, successes, failures, average = session.execute(select(
        func.count(MonitoringResult.id),
        func.coalesce(func.sum(case((MonitoringResult.outcome == "success", 1), else_=0)), 0),
        func.coalesce(func.sum(case((MonitoringResult.outcome == "failure", 1), else_=0)), 0),
        func.avg(case((eligible, MonitoringResult.response_time_ms), else_=None)),
    ).where(*filters)).one()
    latest = session.scalar(select(MonitoringResult).where(*filters).order_by(MonitoringResult.checked_at.desc(), MonitoringResult.id.desc()).limit(1))
    denominator = successes + failures
    return ObservationSummary(window_hours=hours, total_checks=total, successful_checks=successes, failed_checks=failures,
                              observed_uptime_percent=100.0 * successes / denominator if denominator else None,
                              average_response_time_ms=float(average) if average is not None else None,
                              latest_check=ResultResponse.model_validate(latest) if latest else None)


def service_counts(session):
    ranked = _ranked(eligible=True)
    current = (select(MonitoringResult.service_id.label("service_id"), MonitoringResult.outcome.label("outcome"))
               .join(ranked, MonitoringResult.id == ranked.c.result_id).where(ranked.c.rank == 1)).subquery()
    return session.execute(select(
        func.count(MonitoredService.id),
        func.coalesce(func.sum(case((MonitoredService.is_active.is_(True), 1), else_=0)), 0),
        func.coalesce(func.sum(case((MonitoredService.is_active.is_(False), 1), else_=0)), 0),
        func.coalesce(func.sum(case(((MonitoredService.is_active.is_(True)) & (current.c.outcome == "success"), 1), else_=0)), 0),
        func.coalesce(func.sum(case(((MonitoredService.is_active.is_(True)) & (current.c.outcome == "failure"), 1), else_=0)), 0),
        func.coalesce(func.sum(case(((MonitoredService.is_active.is_(True)) & (current.c.outcome.is_(None)), 1), else_=0)), 0),
    ).outerjoin(current, current.c.service_id == MonitoredService.id)).one()
