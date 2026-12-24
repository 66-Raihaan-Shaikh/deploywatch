"""Bounded, process-local scheduler for the supported single-worker deployment."""
import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import anyio
from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError

from app.models import MonitoredService, MonitoringResult
from app.monitoring.execution import MAX_CONCURRENT_CHECKS, MIN_CHECK_SPACING_SECONDS

logger = logging.getLogger(__name__)
PAGE_SIZE = 32
DISPATCH_PER_CYCLE = 2
RETENTION_BATCH_SIZE = 100
RETENTION_INTERVAL_SECONDS = 3600
SHUTDOWN_GRACE_SECONDS = 5


def _utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class MonitoringScheduler:
    def __init__(self, database, executor, settings):
        self.database = database
        self.executor = executor
        self.enabled = settings.monitoring_scheduler_enabled
        self.poll_seconds = settings.monitoring_scheduler_poll_seconds
        self.retention_days = settings.monitoring_result_retention_days
        self.last_successful_cycle = None
        self.last_error_category = None
        self._cursor = 0
        self._task = None
        self._jobs: dict[int, asyncio.Task] = {}
        self._next_cleanup = 0.0

    @property
    def running(self):
        return self._task is not None and not self._task.done()

    def start(self):
        if self.enabled and self.executor.enabled and self.executor.allowed_hosts and not self.running:
            self._next_cleanup = time.monotonic() + RETENTION_INTERVAL_SECONDS
            self._task = asyncio.create_task(self._run(), name="deploywatch-monitoring-scheduler")

    async def stop(self):
        if self._task is not None:
            self._task.cancel()
        for task in self._jobs.values():
            task.cancel()
        tasks = list(self._jobs.values()) + ([self._task] if self._task is not None else [])
        if tasks:
            _, pending = await asyncio.wait(tasks, timeout=SHUTDOWN_GRACE_SECONDS)
            if pending:
                logger.warning("Monitoring scheduler shutdown exceeded its grace period")
        if self._task is not None and self._task.done():
            self._task = None

    def _page(self):
        latest = (select(func.max(MonitoringResult.checked_at))
                  .where(MonitoringResult.service_id == MonitoredService.id).correlate(MonitoredService).scalar_subquery())
        current = (select(func.max(MonitoringResult.checked_at))
                   .where(MonitoringResult.service_id == MonitoredService.id,
                          MonitoringResult.config_revision == MonitoredService.monitoring_revision)
                   .correlate(MonitoredService).scalar_subquery())
        with self.database.session_factory() as session:
            return session.execute(select(MonitoredService.id, MonitoredService.target_url,
                                          MonitoredService.check_interval_seconds, latest, current)
                                   .where(MonitoredService.is_active.is_(True), MonitoredService.id > self._cursor)
                                   .order_by(MonitoredService.id).limit(PAGE_SIZE)).all()

    def _cleanup(self):
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.retention_days)
        ranked = (select(MonitoringResult.id.label("id"),
                         func.row_number().over(partition_by=MonitoringResult.service_id,
                             order_by=(MonitoringResult.checked_at.desc(), MonitoringResult.id.desc())).label("rank"))
                  .join(MonitoredService, MonitoringResult.service_id == MonitoredService.id)
                  .where(MonitoringResult.config_revision == MonitoredService.monitoring_revision,
                         MonitoringResult.outcome.in_(("success", "failure")))).subquery()
        protected = select(ranked.c.id).where(ranked.c.rank == 1)
        with self.database.session_factory() as session:
            try:
                ids = session.scalars(select(MonitoringResult.id).where(
                    MonitoringResult.checked_at < cutoff, MonitoringResult.id.not_in(protected))
                    .order_by(MonitoringResult.checked_at, MonitoringResult.id).limit(RETENTION_BATCH_SIZE)).all()
                if ids:
                    session.execute(delete(MonitoringResult).where(MonitoringResult.id.in_(ids), MonitoringResult.checked_at < cutoff))
                session.commit()
            except Exception:
                session.rollback()
                raise

    async def _check(self, service_id):
        try:
            await self.executor.check(service_id, trigger_type="scheduled")
        except HTTPException:
            # A service may have been paused, deleted, checked, or disallowed.
            pass
        except SQLAlchemyError:
            self.last_error_category = "database_unavailable"
        except Exception:
            self.last_error_category = "execution_error"

    async def cycle(self):
        rows = await anyio.to_thread.run_sync(self._page)
        if len(rows) < PAGE_SIZE:
            self._cursor = 0
        else:
            self._cursor = rows[-1][0]
        now = datetime.now(timezone.utc)
        capacity = max(0, MAX_CONCURRENT_CHECKS - len(self.executor._in_flight) - len(self._jobs.keys() - self.executor._in_flight))
        remaining = min(DISPATCH_PER_CYCLE, capacity)
        for service_id, target, interval, last, current in rows:
            if remaining <= 0:
                break
            if service_id in self._jobs or service_id in self.executor._in_flight:
                continue
            try:
                host = urlsplit(target).hostname
            except ValueError:
                continue
            if not host or host.lower() not in self.executor.allowed_hosts:
                continue
            if last is not None and now - _utc(last) < timedelta(seconds=MIN_CHECK_SPACING_SECONDS):
                continue
            if current is not None and now - _utc(current) < timedelta(seconds=interval):
                continue
            task = asyncio.create_task(self._check(service_id), name="deploywatch-scheduled-check")
            self._jobs[service_id] = task
            task.add_done_callback(lambda _, identifier=service_id: self._jobs.pop(identifier, None))
            remaining -= 1
        self.last_successful_cycle = now
        self.last_error_category = None

    async def _run(self):
        delay = self.poll_seconds
        while True:
            try:
                await self.cycle()
                if time.monotonic() >= self._next_cleanup:
                    await anyio.to_thread.run_sync(self._cleanup)
                    self._next_cleanup = time.monotonic() + RETENTION_INTERVAL_SECONDS
                delay = self.poll_seconds
            except SQLAlchemyError:
                if self.last_error_category != "database_unavailable":
                    logger.warning("Monitoring scheduler database unavailable")
                self.last_error_category = "database_unavailable"
                delay = min(60, max(self.poll_seconds, delay * 2))
            except Exception:
                if self.last_error_category != "scheduler_error":
                    logger.warning("Monitoring scheduler cycle failed")
                self.last_error_category = "scheduler_error"
                delay = min(60, max(self.poll_seconds, delay * 2))
            await self._sleep(delay)

    async def _sleep(self, delay):
        await asyncio.sleep(delay)
