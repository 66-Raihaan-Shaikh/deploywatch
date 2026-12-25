import asyncio
import ssl
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import httpx
import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from app.db.base import Base
from app.main import create_app
from app.models import MonitoringResult
from app.monitoring.execution import MAX_CONCURRENT_CHECKS
from app.monitoring.transport import DnsFailure, ProbeResult, UnsafeTarget


@pytest.fixture
def application(tmp_path):
    app = create_app(f"sqlite+pysqlite:///{(tmp_path / 'monitor.sqlite').as_posix()}")
    @event.listens_for(app.state.database.engine, "connect")
    def foreign_keys(dbapi_connection, connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(app.state.database.engine)
    yield app
    app.state.database.dispose()


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def create(client, name="Example"):
    response = await client.post("/api/v1/services", json={"name": name, "target_url": "https://example.com"})
    assert response.status_code == 201
    return response.json()["id"]


@pytest.mark.anyio
async def test_manual_success_persistence_history_and_stale_config(application, monkeypatch):
    executor = application.state.monitoring
    executor.enabled = True
    executor.allowed_hosts = frozenset({"example.com"})
    async def probe(url, timeout):
        assert url == "https://example.com" and timeout == 10
        return ProbeResult(status_code=200)
    monkeypatch.setattr(executor.probe, "get", probe)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service_id = await create(client)
        assert (await client.get(f"/api/v1/services/{service_id}")).json()["monitoring_status"] == "unknown"
        response = await client.post(f"/api/v1/services/{service_id}/check")
        assert response.status_code == 200
        assert response.json()["outcome"] == "success" and response.json()["http_status_code"] == 200
        assert (await client.post(f"/api/v1/services/{service_id}/check")).status_code == 429
        service = (await client.get(f"/api/v1/services/{service_id}")).json()
        assert service["monitoring_status"] == "up" and service["latest_check_is_current"] is True
        history = (await client.get(f"/api/v1/services/{service_id}/checks?limit=1")).json()
        assert history["total"] == 1 and history["items"][0]["id"] == response.json()["id"]
        summary = (await client.get(f"/api/v1/services/{service_id}/summary")).json()
        assert summary["total_checks"] == 1 and summary["observed_uptime_percent"] == 100
        aggregate = (await client.get("/api/v1/monitoring/summary")).json()
        assert aggregate["up_services"] == 1 and aggregate["total_services"] == 1
        updated = await client.patch(f"/api/v1/services/{service_id}", json={"target_url": "https://other.example"})
        assert updated.json()["monitoring_status"] == "unknown"
        assert updated.json()["latest_check_is_current"] is False
        paused = await client.patch(f"/api/v1/services/{service_id}", json={"is_active": False})
        assert paused.json()["monitoring_status"] == "paused"
        assert (await client.post(f"/api/v1/services/{service_id}/check")).status_code == 409
        assert (await client.delete(f"/api/v1/services/{service_id}")).status_code == 204
        with application.state.database.session_factory() as session:
            assert session.scalars(select(MonitoringResult)).all() == []


@pytest.mark.anyio
async def test_disabled_and_allowlist_and_unknown(application):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service_id = await create(client)
        assert (await client.post(f"/api/v1/services/{service_id}/check")).status_code == 503
        assert (await client.post("/api/v1/services/999999/check")).status_code == 404
        application.state.monitoring.enabled = True
        assert (await client.post(f"/api/v1/services/{service_id}/check")).status_code == 403
        empty = (await client.get(f"/api/v1/services/{service_id}/summary")).json()
        assert empty["total_checks"] == 0 and empty["observed_uptime_percent"] is None and empty["average_response_time_ms"] is None
        assert (await client.get(f"/api/v1/services/{service_id}/checks?limit=101")).status_code == 422
        assert (await client.get("/api/v1/monitoring/summary?hours=0")).status_code == 422


@pytest.mark.parametrize("error,outcome,category", [
    (DnsFailure("DNS resolution failed"), "failure", "dns_error"),
    (DnsFailure("DNS resolution capacity unavailable"), "internal_error", "dns_capacity"),
    (httpx.ConnectError("private detail"), "failure", "connection_error"),
    (httpx.ReadTimeout("private detail"), "failure", "timeout"),
    (UnsafeTarget("private detail"), "policy_blocked", "unsafe_target"),
    (RuntimeError("private detail"), "internal_error", "internal_error"),
])
@pytest.mark.anyio
async def test_failures_are_safe_and_persisted(application, monkeypatch, error, outcome, category):
    executor = application.state.monitoring
    executor.enabled = True
    executor.allowed_hosts = frozenset({"example.com"})
    async def probe(url, timeout):
        raise error
    monkeypatch.setattr(executor.probe, "get", probe)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service_id = await create(client)
        response = await client.post(f"/api/v1/services/{service_id}/check")
        assert response.status_code == 200
        result = response.json()
        assert (result["outcome"], result["error_category"], result["http_status_code"]) == (outcome, category, None)
        assert "private detail" not in response.text
        service = (await client.get(f"/api/v1/services/{service_id}")).json()
        assert service["monitoring_status"] == ("down" if outcome == "failure" else "unknown")
        summary = (await client.get(f"/api/v1/services/{service_id}/summary")).json()
        assert summary["observed_uptime_percent"] == (0 if outcome == "failure" else None)


@pytest.mark.anyio
async def test_tls_error_and_unexpected_status(application, monkeypatch):
    executor = application.state.monitoring
    executor.enabled = True
    executor.allowed_hosts = frozenset({"example.com"})
    async def tls_failure(url, timeout):
        try:
            raise ssl.SSLCertVerificationError("sensitive")
        except ssl.SSLError as exc:
            raise httpx.ConnectError("details") from exc
    monkeypatch.setattr(executor.probe, "get", tls_failure)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        first = await create(client, "TLS")
        result = (await client.post(f"/api/v1/services/{first}/check")).json()
        assert result["error_category"] == "tls_error" and result["http_status_code"] is None
        async def wrong_status(url, timeout):
            return ProbeResult(status_code=503)
        monkeypatch.setattr(executor.probe, "get", wrong_status)
        second = await create(client, "Status")
        result = (await client.post(f"/api/v1/services/{second}/check")).json()
        assert result["outcome"] == "failure" and result["error_category"] == "unexpected_status" and result["http_status_code"] == 503


@pytest.mark.anyio
async def test_history_summary_excludes_non_observations(application):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service_id = await create(client)
        now = datetime.now(timezone.utc)
        with application.state.database.session_factory() as session:
            for index, (outcome, duration) in enumerate([("success", 10), ("failure", 30), ("internal_error", None), ("policy_blocked", None)]):
                session.add(MonitoringResult(service_id=service_id, checked_at=now + timedelta(seconds=index), outcome=outcome,
                                             response_time_ms=duration, trigger_type="manual", config_revision=1))
            session.commit()
        response = (await client.get(f"/api/v1/services/{service_id}/checks?limit=2&offset=1")).json()
        assert response["total"] == 4 and [entry["outcome"] for entry in response["items"]] == ["internal_error", "failure"]
        summary = (await client.get(f"/api/v1/services/{service_id}/summary")).json()
        assert (summary["total_checks"], summary["successful_checks"], summary["failed_checks"]) == (4, 1, 1)
        assert summary["observed_uptime_percent"] == 50 and summary["average_response_time_ms"] == 20
        assert (await client.get(f"/api/v1/services/{service_id}")).json()["monitoring_status"] == "down"


@pytest.mark.anyio
async def test_concurrency_and_cancellation_release(application, monkeypatch):
    executor = application.state.monitoring
    executor.enabled = True
    executor.allowed_hosts = frozenset({"example.com"})
    entered = asyncio.Event()
    release = asyncio.Event()
    async def probe(url, timeout):
        entered.set()
        await release.wait()
        return ProbeResult(status_code=200)
    monkeypatch.setattr(executor.probe, "get", probe)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        ids = [await create(client, str(index)) for index in range(MAX_CONCURRENT_CHECKS + 1)]
        running = [asyncio.create_task(client.post(f"/api/v1/services/{service_id}/check")) for service_id in ids[:-1]]
        await entered.wait()
        await asyncio.sleep(0)
        assert (await client.post(f"/api/v1/services/{ids[0]}/check")).status_code == 409
        assert (await client.post(f"/api/v1/services/{ids[-1]}/check")).status_code == 429
        running[0].cancel()
        with pytest.raises(asyncio.CancelledError):
            await running[0]
        release.set()
        await asyncio.gather(*running[1:])
        assert (await client.post(f"/api/v1/services/{ids[0]}/check")).status_code == 200


@pytest.mark.anyio
async def test_database_errors_are_generic(application):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application, raise_app_exceptions=False), base_url="http://test") as client:
        with patch.object(application.state.database, "session_factory", side_effect=SQLAlchemyError("secret database detail")):
            response = await client.get("/api/v1/monitoring/summary")
        assert response.status_code == 503 and "secret" not in response.text


def test_failed_result_commit_rolls_back(application):
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.return_value = object()
    session.commit.side_effect = SQLAlchemyError("private database error")
    result = MonitoringResult(service_id=123, checked_at=datetime.now(timezone.utc), outcome="success",
                              trigger_type="manual", config_revision=1)
    with patch.object(application.state.database, "session_factory", return_value=session):
        with pytest.raises(SQLAlchemyError):
            application.state.monitoring._persist(result)
    session.rollback.assert_called_once()


@pytest.mark.anyio
async def test_configuration_changed_during_check_is_not_current(application, monkeypatch):
    executor = application.state.monitoring
    executor.enabled = True
    executor.allowed_hosts = frozenset({"example.com"})
    entered, finish = asyncio.Event(), asyncio.Event()

    async def probe(url, timeout):
        entered.set()
        await finish.wait()
        return ProbeResult(status_code=200)

    monkeypatch.setattr(executor.probe, "get", probe)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service_id = await create(client)
        task = asyncio.create_task(client.post(f"/api/v1/services/{service_id}/check"))
        await entered.wait()
        assert (await client.patch(f"/api/v1/services/{service_id}", json={"expected_status_code": 204})).status_code == 200
        finish.set()
        assert (await task).json()["outcome"] == "success"
        service = (await client.get(f"/api/v1/services/{service_id}")).json()
        assert service["monitoring_status"] == "unknown" and service["latest_check_is_current"] is False


@pytest.mark.anyio
async def test_allowlist_denial_does_not_probe(application, monkeypatch):
    application.state.monitoring.enabled = True
    async def forbidden(*args):
        pytest.fail("Unapproved host was contacted")
    monkeypatch.setattr(application.state.monitoring.probe, "get", forbidden)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service_id = await create(client)
        assert (await client.post(f"/api/v1/services/{service_id}/check")).status_code == 403
        assert (await client.get(f"/api/v1/services/{service_id}/checks")).json()["total"] == 0


@pytest.mark.anyio
async def test_bounded_timeseries_uses_individual_observations_and_preserves_gaps(application):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        first = await create(client, "First")
        second = await create(client, "Second")
        now = datetime.now(timezone.utc) - timedelta(seconds=10)
        with application.state.database.session_factory() as session:
            for service_id, outcome, duration in [(first, "success", 10), (first, "failure", 30),
                                                  (second, "success", 80), (second, "policy_blocked", 999)]:
                session.add(MonitoringResult(service_id=service_id, checked_at=now, outcome=outcome,
                                             response_time_ms=duration, trigger_type="manual", config_revision=1))
            session.commit()
        response = await client.get("/api/v1/monitoring/timeseries?hours=1")
        assert response.status_code == 200
        buckets = response.json()["buckets"]
        assert len(buckets) == 48
        measured = [bucket for bucket in buckets if bucket["average_response_time_ms"] is not None]
        assert len(measured) == 1
        assert buckets[-1]["average_response_time_ms"] == 40
        assert measured[0]["average_response_time_ms"] == 40
        assert measured[0]["policy_blocked_checks"] == 1
        assert any(bucket["average_response_time_ms"] is None for bucket in buckets)
        service_series = (await client.get(f"/api/v1/monitoring/timeseries?hours=1&service_id={first}")).json()
        assert [bucket["average_response_time_ms"] for bucket in service_series["buckets"] if bucket["average_response_time_ms"] is not None] == [20]
        assert (await client.get("/api/v1/monitoring/timeseries?hours=721")).status_code == 422
        assert (await client.get("/api/v1/monitoring/timeseries?service_id=999999")).status_code == 404
        recent = (await client.get("/api/v1/monitoring/recent?limit=2")).json()
        assert len(recent) == 2 and recent[0]["service_name"] == "Second"
        await client.patch(f"/api/v1/services/{first}", json={"expected_status_code": 204})
        history = (await client.get(f"/api/v1/services/{first}/checks")).json()
        assert all(item["config_revision"] == 1 and item["is_current_configuration"] is False for item in history["items"])


@pytest.mark.anyio
async def test_timeseries_boundaries_missing_latency_and_recent_limits(application):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service_id = await create(client)
        fixed_now = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        start = fixed_now + timedelta(seconds=1) - timedelta(hours=1)
        records = [(start - timedelta(microseconds=1), "success", 999),
                   (start, "success", 10),
                   (start + timedelta(seconds=75) - timedelta(microseconds=1), "failure", None),
                   (start + timedelta(seconds=75), "success", 30),
                   (fixed_now + timedelta(seconds=1), "success", 999)]
        with application.state.database.session_factory() as session:
            for checked_at, outcome, duration in records:
                session.add(MonitoringResult(service_id=service_id, checked_at=checked_at, outcome=outcome,
                                             response_time_ms=duration, trigger_type="manual", config_revision=1))
            session.commit()
        with patch("app.api.v1.monitoring.datetime", wraps=datetime) as clock:
            clock.now.return_value = fixed_now
            buckets = (await client.get(f"/api/v1/monitoring/timeseries?hours=1&service_id={service_id}")).json()["buckets"]
        assert (buckets[0]["successful_checks"], buckets[0]["failed_checks"], buckets[0]["average_response_time_ms"]) == (1, 1, 10)
        assert (buckets[1]["successful_checks"], buckets[1]["average_response_time_ms"]) == (1, 30)
        assert sum(bucket["successful_checks"] for bucket in buckets) == 2
        assert (await client.get("/api/v1/monitoring/recent?limit=51")).status_code == 422
        assert (await client.get("/api/v1/monitoring/timeseries?hours=0")).status_code == 422
        assert (await client.get("/api/v1/monitoring/timeseries?service_id=0")).status_code == 422
