"""Monitoring execution with process-local admission control and isolated sessions."""
import ssl
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx
import anyio
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Incident, MonitoredService, MonitoringResult
from app.monitoring.transport import DnsFailure, SecureHttpProbe, UnsafeTarget

MAX_CONCURRENT_CHECKS = 4
MIN_CHECK_SPACING_SECONDS = 5


def _tls_failure(error: BaseException) -> bool:
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        if isinstance(error, ssl.SSLError):
            return True
        error = error.__cause__ or error.__context__
    return False


class MonitoringExecutor:
    def __init__(self, database, enabled: bool, allowed_hosts: str):
        self.database = database
        self.enabled = enabled
        self.allowed_hosts = frozenset(host.strip().lower() for host in allowed_hosts.split(",") if host.strip())
        self.probe = SecureHttpProbe()
        self._in_flight: set[int] = set()

    def _snapshot(self, service_id: int, trigger_type: str):
        with self.database.session_factory() as session:
            service = session.get(MonitoredService, service_id)
            if service is None:
                raise HTTPException(status_code=404, detail="Service not found")
            if not service.is_active:
                raise HTTPException(status_code=409, detail="Service is paused")
            if not self.enabled:
                raise HTTPException(status_code=503, detail="Outbound monitoring is disabled")
            try:
                host = urlsplit(service.target_url).hostname
            except ValueError:
                host = None
            if not host or host.lower() not in self.allowed_hosts:
                raise HTTPException(status_code=403, detail="Target host is not approved")
            last = session.scalar(select(MonitoringResult.checked_at).where(MonitoringResult.service_id == service_id).order_by(MonitoringResult.checked_at.desc(), MonitoringResult.id.desc()).limit(1))
            if last is not None:
                if last.tzinfo is None:
                    last = last.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - last < timedelta(seconds=MIN_CHECK_SPACING_SECONDS):
                    raise HTTPException(status_code=429, detail="Please wait before checking this service again")
            if trigger_type == "scheduled":
                current = session.scalar(select(MonitoringResult.checked_at).where(
                    MonitoringResult.service_id == service_id,
                    MonitoringResult.config_revision == service.monitoring_revision,
                ).order_by(MonitoringResult.checked_at.desc(), MonitoringResult.id.desc()).limit(1))
                if current is not None:
                    if current.tzinfo is None:
                        current = current.replace(tzinfo=timezone.utc)
                    if datetime.now(timezone.utc) - current < timedelta(seconds=service.check_interval_seconds):
                        raise HTTPException(status_code=409, detail="Service is not due")
            return service.target_url, service.request_timeout_seconds, service.expected_status_code, service.monitoring_revision

    def _persist(self, result: MonitoringResult) -> MonitoringResult:
        with self.database.session_factory() as session:
            service = session.scalar(select(MonitoredService).where(MonitoredService.id == result.service_id).with_for_update())
            if service is None:
                raise HTTPException(status_code=404, detail="Service not found")
            try:
                session.add(result)
                if service.is_active and service.monitoring_revision == result.config_revision and result.outcome in ("success", "failure"):
                    incident = session.scalar(select(Incident).where(Incident.service_id == result.service_id, Incident.resolved_at.is_(None)))
                    if result.outcome == "failure" and incident is None:
                        session.add(Incident(service_id=result.service_id, started_at=result.checked_at,
                                             failure_reason=result.error_description, config_revision=result.config_revision))
                    elif result.outcome == "success" and incident is not None:
                        incident.resolved_at = result.checked_at
                session.commit()
                session.refresh(result)
            except Exception:
                session.rollback()
                raise
        return result

    async def check(self, service_id: int, trigger_type: str = "manual") -> MonitoringResult:
        if trigger_type not in ("manual", "scheduled"):
            raise ValueError("Unsupported check trigger")
        if service_id in self._in_flight:
            raise HTTPException(status_code=409, detail="A check is already in progress")
        if len(self._in_flight) >= MAX_CONCURRENT_CHECKS:
            raise HTTPException(status_code=429, detail="Monitoring capacity reached")
        self._in_flight.add(service_id)
        try:
            target, timeout, expected, revision = await anyio.to_thread.run_sync(self._snapshot, service_id, trigger_type)

            start = time.monotonic()
            outcome, category, description, status_code = "success", None, None, None
            try:
                response = await self.probe.get(target, timeout)
                status_code = response.status_code
                if status_code != expected:
                    outcome, category, description = "failure", "unexpected_status", "Unexpected HTTP status"
            except UnsafeTarget:
                outcome, category, description = "policy_blocked", "unsafe_target", "Target blocked by network policy"
            except DnsFailure as exc:
                if str(exc) == "DNS resolution capacity unavailable":
                    outcome, category, description = "internal_error", "dns_capacity", "DNS capacity unavailable"
                else:
                    outcome, category, description = "failure", "dns_error", "DNS resolution failed"
            except (TimeoutError, httpx.TimeoutException):
                outcome, category, description = "failure", "timeout", "Check timed out"
            except httpx.ConnectError as exc:
                category = "tls_error" if _tls_failure(exc) else "connection_error"
                outcome, description = "failure", "TLS verification or handshake failed" if category == "tls_error" else "Connection failed"
            except httpx.RequestError:
                outcome, category, description = "failure", "connection_error", "Network request failed"
            except Exception:
                outcome, category, description = "internal_error", "internal_error", "Monitoring could not complete"
            elapsed = max(0.0, (time.monotonic() - start) * 1000)
            result = MonitoringResult(service_id=service_id, checked_at=datetime.now(timezone.utc), outcome=outcome,
                                      http_status_code=status_code, response_time_ms=elapsed if outcome in ("success", "failure") else None,
                                      error_category=category, error_description=description, trigger_type=trigger_type, config_revision=revision)
            return await anyio.to_thread.run_sync(self._persist, result)
        finally:
            self._in_flight.discard(service_id)
