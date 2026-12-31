from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from app.db.base import Base
from app.main import create_app
from app.models import Incident, MonitoredService, MonitoringResult


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def application(tmp_path):
    app = create_app(f"sqlite+pysqlite:///{(tmp_path / 'events.sqlite').as_posix()}")
    Base.metadata.create_all(app.state.database.engine)
    yield app
    app.state.database.dispose()


def result(service_id, outcome, revision=1):
    return MonitoringResult(service_id=service_id, checked_at=datetime.now(timezone.utc),
                            outcome=outcome, trigger_type="manual", config_revision=revision,
                            error_description="Unexpected HTTP status" if outcome == "failure" else None)


def test_incident_transitions_ignore_non_target_and_stale_results(application):
    with application.state.database.session_factory() as session:
        service = MonitoredService(name="Example", target_url="https://example.com", check_interval_seconds=60, is_active=True)
        session.add(service)
        session.commit()
        service_id = service.id
    persist = application.state.monitoring._persist
    persist(result(service_id, "failure"))
    persist(result(service_id, "failure"))
    persist(result(service_id, "policy_blocked"))
    persist(result(service_id, "internal_error"))
    persist(result(service_id, "success", revision=0))
    with application.state.database.session_factory() as session:
        incidents = session.scalars(select(Incident)).all()
        assert len(incidents) == 1 and incidents[0].resolved_at is None
    persist(result(service_id, "success"))
    with application.state.database.session_factory() as session:
        assert session.scalar(select(Incident)).resolved_at is not None
    persist(result(service_id, "failure"))
    with application.state.database.session_factory() as session:
        assert len(session.scalars(select(Incident)).all()) == 2


@pytest.mark.anyio
async def test_deployment_api_and_incident_listing(application):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test") as client:
        service = await client.post("/api/v1/services", json={"name": "Example", "target_url": "https://example.com"})
        service_id = service.json()["id"]
        payload = {"service_id": service_id, "version": "  v1  ", "environment": "staging", "outcome": "success", "notes": "Release"}
        created = await client.post("/api/v1/deployments", json=payload)
        assert created.status_code == 201 and created.json()["version"] == "v1"
        assert (await client.get("/api/v1/deployments")).json()[0]["service_name"] == "Example"
        assert len((await client.get(f"/api/v1/deployments?service_id={service_id}")).json()) == 1
        assert (await client.get("/api/v1/deployments?service_id=999")).json() == []
        application.state.monitoring._persist(result(service_id, "failure"))
        overview = (await client.get("/api/v1/events/overview")).json()
        assert overview["active_incidents"] == 1 and overview["open_incidents"][0]["service_name"] == "Example"
        assert overview["recent_deployments"][0]["version"] == "v1"
        application.state.monitoring._persist(result(service_id, "success"))
        overview = (await client.get("/api/v1/events/overview")).json()
        assert overview["active_incidents"] == 0 and len(overview["recent_recoveries"]) == 1
        assert (await client.post("/api/v1/deployments", json={**payload, "service_id": 999})).status_code == 404
        assert (await client.post("/api/v1/deployments", json={**payload, "version": " "})).status_code == 422
        assert (await client.get("/api/v1/incidents?limit=101")).status_code == 422
        assert len((await client.get("/api/v1/incidents")).json()) == 1
