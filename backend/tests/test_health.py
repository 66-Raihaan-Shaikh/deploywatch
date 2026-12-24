import json
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.health import liveness, readiness


def test_health_routes_are_registered(app):
    paths = {route.path for route in app.routes}
    assert "/api/v1/health/live" in paths
    assert "/api/v1/health/ready" in paths


def test_liveness_reports_live():
    assert liveness() == {"status": "live"}


def test_readiness_reports_database_available(app):
    request = SimpleNamespace(app=app)
    assert readiness(request) == {"status": "ready", "database": "available"}


def test_readiness_returns_safe_service_unavailable_when_database_fails(app):
    request = SimpleNamespace(app=app)
    with patch.object(app.state.database.engine, "connect", side_effect=SQLAlchemyError("connection failure")):
        response = readiness(request)
    assert response.status_code == 503
    assert json.loads(response.body) == {"status": "not_ready", "database": "unavailable"}
    assert b"connection failure" not in response.body
