import asyncio
from datetime import datetime, timedelta, timezone

import pytest
import httpx
from pydantic import ValidationError
from fastapi import HTTPException
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.monitoring import scheduler_status
from app.core.config import Settings
from app.db.base import Base
from app.main import create_app
from app.models import MonitoredService, MonitoringResult
from app.monitoring.scheduler import DISPATCH_PER_CYCLE, MonitoringScheduler
from app.monitoring.transport import ProbeResult


@pytest.fixture
def application(tmp_path):
    app = create_app(f"sqlite+pysqlite:///{(tmp_path / 'scheduler.sqlite').as_posix()}")
    app.state.scheduler.enabled = False
    app.state.monitoring.enabled = False
    app.state.monitoring.allowed_hosts = frozenset()

    @event.listens_for(app.state.database.engine, "connect")
    def foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(app.state.database.engine)
    yield app
    app.state.database.dispose()


@pytest.fixture
def anyio_backend():
    return "asyncio"


def add_service(app, name, active=True, target="https://example.com"):
    with app.state.database.session_factory() as session:
        service = MonitoredService(name=name, target_url=target, is_active=active, check_interval_seconds=60)
        session.add(service)
        session.commit()
        return service.id


def configure(app):
    app.state.monitoring.enabled = True
    app.state.monitoring.allowed_hosts = frozenset({"example.com"})
    app.state.scheduler.enabled = True


async def finish_jobs(scheduler):
    if scheduler._jobs:
        await asyncio.gather(*list(scheduler._jobs.values()))
    await asyncio.sleep(0)


@pytest.mark.anyio
async def test_disabled_defaults_and_lifespan(application):
    assert Settings.model_fields["monitoring_scheduler_enabled"].default is False
    scheduler = application.state.scheduler
    assert scheduler_status(type("Request", (), {"app": application})()).state == "disabled"
    scheduler.enabled = True
    async with application.router.lifespan_context(application):
        assert not scheduler.running
    application.state.monitoring.enabled = True
    async with application.router.lifespan_context(application):
        assert not scheduler.running  # Empty allowlist fails closed.
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        status = await client.get("/api/v1/monitoring/scheduler/status")
        assert status.status_code == 200 and status.json()["state"] == "disabled"


@pytest.mark.parametrize("field,value", [("monitoring_scheduler_poll_seconds", 0), ("monitoring_scheduler_poll_seconds", 61),
                                        ("monitoring_result_retention_days", 0), ("monitoring_result_retention_days", 3651)])
def test_scheduler_settings_are_bounded(field, value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})


@pytest.mark.anyio
async def test_lifespan_starts_and_stops_scheduler(application, monkeypatch):
    configure(application)
    scheduler = application.state.scheduler
    cycled = asyncio.Event()
    loop = asyncio.get_running_loop()

    def page():
        loop.call_soon_threadsafe(cycled.set)
        return []

    monkeypatch.setattr(scheduler, "_page", page)
    async with application.router.lifespan_context(application):
        await asyncio.wait_for(cycled.wait(), 2)
        assert scheduler.running
        assert scheduler_status(type("Request", (), {"app": application})()).state == "running"
    assert not scheduler.running and not scheduler._jobs


@pytest.mark.anyio
async def test_due_interval_fairness_and_no_replay(application, monkeypatch):
    configure(application)
    scheduler = application.state.scheduler
    ids = [add_service(application, str(i)) for i in range(5)]
    paused = add_service(application, "paused", active=False)
    unapproved = add_service(application, "unapproved", target="https://other.example")
    calls = []

    async def probe(target, timeout):
        calls.append(target)
        return ProbeResult(status_code=200)

    monkeypatch.setattr(application.state.monitoring.probe, "get", probe)
    for _ in range(3):
        await scheduler.cycle()
        assert len(scheduler._jobs) <= DISPATCH_PER_CYCLE
        await finish_jobs(scheduler)
    with application.state.database.session_factory() as session:
        results = session.scalars(select(MonitoringResult)).all()
        assert {r.service_id for r in results} == set(ids)
        assert all(r.trigger_type == "scheduled" for r in results)
        assert paused not in {r.service_id for r in results} and unapproved not in {r.service_id for r in results}
    await scheduler.cycle()
    await finish_jobs(scheduler)
    assert len(calls) == 5
    # Recreating the scheduler simulates restart; recent checks remain not due.
    restarted = MonitoringScheduler(application.state.database, application.state.monitoring, Settings())
    await restarted.cycle()
    await finish_jobs(restarted)
    assert len(calls) == 5


@pytest.mark.anyio
async def test_round_robin_reaches_later_pages(application, monkeypatch):
    configure(application)
    with application.state.database.session_factory() as session:
        services = [MonitoredService(name=str(i), target_url="https://example.com", is_active=True,
                                     check_interval_seconds=60) for i in range(35)]
        session.add_all(services)
        session.commit()
        ids = [service.id for service in services]

    async def probe(target, timeout):
        return ProbeResult(status_code=200)

    monkeypatch.setattr(application.state.monitoring.probe, "get", probe)
    await application.state.scheduler.cycle()
    await finish_jobs(application.state.scheduler)
    await application.state.scheduler.cycle()
    await finish_jobs(application.state.scheduler)
    with application.state.database.session_factory() as session:
        checked = {result.service_id for result in session.scalars(select(MonitoringResult)).all()}
    assert ids[0] in checked and ids[32] in checked
@pytest.mark.anyio
async def test_manual_check_and_scheduler_share_guard(application, monkeypatch):
    configure(application)
    service_id = add_service(application, "example")
    entered, release = asyncio.Event(), asyncio.Event()

    async def probe(target, timeout):
        entered.set()
        await release.wait()
        return ProbeResult(status_code=200)

    monkeypatch.setattr(application.state.monitoring.probe, "get", probe)
    manual = asyncio.create_task(application.state.monitoring.check(service_id))
    await asyncio.wait_for(entered.wait(), 2)
    await application.state.scheduler.cycle()
    assert not application.state.scheduler._jobs
    release.set()
    assert (await manual).trigger_type == "manual"
    await application.state.scheduler.cycle()
    assert not application.state.scheduler._jobs


@pytest.mark.anyio
async def test_resume_and_revision_change_become_due_after_spacing(application, monkeypatch):
    configure(application)
    service_id = add_service(application, "paused", active=False)

    async def probe(target, timeout):
        return ProbeResult(status_code=200)

    monkeypatch.setattr(application.state.monitoring.probe, "get", probe)
    await application.state.scheduler.cycle()
    assert not application.state.scheduler._jobs
    with application.state.database.session_factory() as session:
        service = session.get(MonitoredService, service_id)
        service.is_active = True
        service.monitoring_revision += 1
        session.commit()
    await application.state.scheduler.cycle()
    await finish_jobs(application.state.scheduler)
    with application.state.database.session_factory() as session:
        result = session.scalar(select(MonitoringResult))
        assert result.config_revision == 2
        result.checked_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        service = session.get(MonitoredService, service_id)
        service.monitoring_revision += 1
        session.commit()
    await application.state.scheduler.cycle()
    await finish_jobs(application.state.scheduler)
    with application.state.database.session_factory() as session:
        assert len(session.scalars(select(MonitoringResult)).all()) == 2


@pytest.mark.anyio
async def test_interval_change_recalculates_due_time(application, monkeypatch):
    configure(application)
    service_id = add_service(application, "interval")
    with application.state.database.session_factory() as session:
        session.add(MonitoringResult(service_id=service_id, checked_at=datetime.now(timezone.utc) - timedelta(seconds=40),
                                     outcome="success", trigger_type="manual", config_revision=1))
        session.commit()

    async def probe(target, timeout):
        return ProbeResult(status_code=200)

    monkeypatch.setattr(application.state.monitoring.probe, "get", probe)
    await application.state.scheduler.cycle()
    assert not application.state.scheduler._jobs
    with application.state.database.session_factory() as session:
        service = session.get(MonitoredService, service_id)
        service.check_interval_seconds = 30
        session.commit()
    await application.state.scheduler.cycle()
    await finish_jobs(application.state.scheduler)
    with application.state.database.session_factory() as session:
        results = session.scalars(select(MonitoringResult).order_by(MonitoringResult.id)).all()
        assert len(results) == 2 and results[-1].trigger_type == "scheduled"


@pytest.mark.anyio
async def test_deleted_service_during_check_is_not_recreated(application, monkeypatch):
    configure(application)
    service_id = add_service(application, "delete")
    entered, release = asyncio.Event(), asyncio.Event()

    async def probe(target, timeout):
        entered.set()
        await release.wait()
        return ProbeResult(status_code=200)

    monkeypatch.setattr(application.state.monitoring.probe, "get", probe)
    await application.state.scheduler.cycle()
    await asyncio.wait_for(entered.wait(), 2)
    with application.state.database.session_factory() as session:
        session.delete(session.get(MonitoredService, service_id))
        session.commit()
    release.set()
    await finish_jobs(application.state.scheduler)
    with application.state.database.session_factory() as session:
        assert session.get(MonitoredService, service_id) is None
        assert not session.scalars(select(MonitoringResult)).all()


def test_retention_preserves_latest_eligible_and_recent(application):
    service_id = add_service(application, "retain")
    now = datetime.now(timezone.utc)
    with application.state.database.session_factory() as session:
        for days, outcome in [(60, "failure"), (45, "success"), (40, "internal_error"), (1, "internal_error")]:
            session.add(MonitoringResult(service_id=service_id, checked_at=now - timedelta(days=days), outcome=outcome,
                                         trigger_type="manual", config_revision=1))
        session.commit()
    application.state.scheduler._cleanup()
    with application.state.database.session_factory() as session:
        remaining = session.scalars(select(MonitoringResult).order_by(MonitoringResult.checked_at)).all()
        assert [r.outcome for r in remaining] == ["success", "internal_error"]
        assert session.get(MonitoredService, service_id) is not None


def test_retention_deletes_at_most_one_bounded_batch(application):
    service_id = add_service(application, "batch")
    old = datetime.now(timezone.utc) - timedelta(days=60)
    with application.state.database.session_factory() as session:
        session.add_all([MonitoringResult(service_id=service_id, checked_at=old, outcome="internal_error",
                                          trigger_type="manual", config_revision=1) for _ in range(105)])
        session.commit()
    application.state.scheduler._cleanup()
    with application.state.database.session_factory() as session:
        assert len(session.scalars(select(MonitoringResult)).all()) == 5


@pytest.mark.anyio
async def test_scheduler_recovers_from_database_failure(application, monkeypatch):
    scheduler = application.state.scheduler
    calls = 0
    recovered = asyncio.Event()

    def page():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise SQLAlchemyError("private details")
        return []

    async def sleep(delay):
        if calls == 1:
            assert scheduler.last_error_category == "database_unavailable"
            assert delay >= scheduler.poll_seconds
            await asyncio.sleep(0)
        else:
            recovered.set()
            await asyncio.Event().wait()

    monkeypatch.setattr(scheduler, "_page", page)
    monkeypatch.setattr(scheduler, "_sleep", sleep)
    task = asyncio.create_task(scheduler._run())
    await asyncio.wait_for(recovered.wait(), 2)
    assert scheduler.last_error_category is None and scheduler.last_successful_cycle is not None
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.anyio
async def test_stale_observation_and_configuration_revision(application):
    service_id = add_service(application, "stale")
    with application.state.database.session_factory() as session:
        session.add(MonitoringResult(service_id=service_id, checked_at=datetime.now(timezone.utc) - timedelta(minutes=10),
                                     outcome="success", trigger_type="manual", config_revision=1))
        session.commit()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service = (await client.get(f"/api/v1/services/{service_id}")).json()
        assert service["monitoring_status"] == "up" and service["monitoring_is_stale"] is True
        assert service["last_observed_at"] is not None
        aggregate = (await client.get("/api/v1/monitoring/summary")).json()
        assert aggregate["up_services"] == 1 and aggregate["stale_services"] == 1
        changed = (await client.patch(f"/api/v1/services/{service_id}", json={"expected_status_code": 201})).json()
        assert changed["monitoring_status"] == "unknown" and changed["monitoring_is_stale"] is None
        paused = (await client.patch(f"/api/v1/services/{service_id}", json={"is_active": False})).json()
        assert paused["monitoring_status"] == "paused" and paused["monitoring_is_stale"] is None


@pytest.mark.anyio
async def test_stop_cancels_in_flight_scheduled_check(application, monkeypatch):
    configure(application)
    add_service(application, "shutdown")
    entered, cancelled = asyncio.Event(), asyncio.Event()

    async def probe(target, timeout):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    monkeypatch.setattr(application.state.monitoring.probe, "get", probe)
    async with application.router.lifespan_context(application):
        await asyncio.wait_for(entered.wait(), 3)
    assert cancelled.is_set()
    assert not application.state.scheduler._jobs
    assert not application.state.monitoring._in_flight
    with application.state.database.session_factory() as session:
        assert not session.scalars(select(MonitoringResult)).all()


@pytest.mark.anyio
async def test_scheduler_never_queues_past_global_capacity(application, monkeypatch):
    configure(application)
    for index in range(10):
        add_service(application, str(index))
    entered = asyncio.Event()

    async def probe(target, timeout):
        entered.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(application.state.monitoring.probe, "get", probe)
    scheduler = application.state.scheduler
    await scheduler.cycle()
    await asyncio.wait_for(entered.wait(), 2)
    await scheduler.cycle()
    await asyncio.sleep(0)
    await scheduler.cycle()
    assert len(scheduler._jobs) <= 4
    assert len(application.state.monitoring._in_flight) <= 4
    await scheduler.stop()
    assert not scheduler._jobs and not application.state.monitoring._in_flight


@pytest.mark.anyio
async def test_scheduled_snapshot_rechecks_interval(application, monkeypatch):
    configure(application)
    service_id = add_service(application, "recent")
    with application.state.database.session_factory() as session:
        session.add(MonitoringResult(service_id=service_id, checked_at=datetime.now(timezone.utc) - timedelta(seconds=10),
                                     outcome="success", trigger_type="manual", config_revision=1))
        session.commit()

    async def forbidden(*args):
        pytest.fail("A recent manual check should make this service not due")

    monkeypatch.setattr(application.state.monitoring.probe, "get", forbidden)
    with pytest.raises(HTTPException) as exc:
        await application.state.monitoring.check(service_id, trigger_type="scheduled")
    assert exc.value.status_code == 409
