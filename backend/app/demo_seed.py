"""Explicit, non-destructive initialization for an isolated synthetic demo database."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import inspect, select, text
from app.core.config import get_settings
from app.db.database import Database
from app.models import Deployment, Incident, MonitoredService, MonitoringResult

MARKER = "deploywatch-synthetic-demo-v1"


def preflight(engine):
    with engine.connect() as connection:
        tables = inspect(connection).get_table_names()
        if "demo_marker" in tables:
            if connection.execute(text("SELECT marker FROM demo_marker")).scalars().all() != [MARKER]:
                raise RuntimeError("Demo database marker is invalid")
            expected = {"demo_marker", "alembic_version", "monitored_services", "monitoring_results", "incidents", "deployments"}
            if set(tables) != expected:
                raise RuntimeError("Demo database schema is unexpected")
            counts = {"monitored_services": 2, "monitoring_results": 20, "incidents": 2, "deployments": 2}
            for table, count in counts.items():
                if connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() != count:
                    raise RuntimeError("Demo database contents are unexpected")
            names = set(connection.execute(text("SELECT name FROM monitored_services")).scalars())
            if names != {"DEMO - Storefront", "DEMO - Payments"}:
                raise RuntimeError("Demo database contains unexpected services")
            services = connection.execute(text("SELECT name, target_url, environment, description, check_interval_seconds, request_timeout_seconds, expected_status_code, is_active, monitoring_revision FROM monitored_services")).all()
            expected_services = {
                ("DEMO - Storefront", "https://example.com/", "production", "Synthetic demonstration service", 300, 10, 200, True, 1),
                ("DEMO - Payments", "https://example.org/", "staging", "Synthetic demonstration service", 300, 10, 200, True, 1),
            }
            if {tuple(row) for row in services} != expected_services:
                raise RuntimeError("Demo service configuration is unexpected")
            checks = connection.execute(text("SELECT outcome, http_status_code, error_category, error_description, trigger_type, config_revision, response_time_ms FROM monitoring_results")).all()
            allowed_checks = {("success", 200, None, None, "manual", 1), ("failure", 503, "unexpected_status", "Synthetic unexpected status", "manual", 1)}
            if any(tuple(row[:6]) not in allowed_checks or row[6] is None or not 0 <= row[6] <= 1000 for row in checks):
                raise RuntimeError("Demo observations are unexpected")
            reasons = set(connection.execute(text("SELECT failure_reason FROM incidents")).scalars())
            versions = set(connection.execute(text("SELECT version, environment, outcome, notes FROM deployments")).all())
            if reasons != {"Synthetic unexpected status", "Synthetic timeout"} or versions != {("demo-1.2", "production", "success", "Synthetic demonstration record"), ("demo-0.9", "staging", "failure", "Synthetic demonstration record")}:
                raise RuntimeError("Demo events are unexpected")
            return True
        # Refuse any pre-existing user tables before Alembic can alter them.
        if tables:
            raise RuntimeError("Demo initialization requires an empty database or a marked demo database")
        return False


def seed(engine):
    with engine.begin() as connection:
        tables = inspect(connection).get_table_names()
        if "demo_marker" in tables:
            if connection.execute(text("SELECT marker FROM demo_marker")).scalars().all() != [MARKER]:
                raise RuntimeError("Demo database marker is invalid")
            return
        allowed = {"alembic_version", "monitored_services", "monitoring_results", "incidents", "deployments"}
        if set(tables) != allowed:
            raise RuntimeError("Demo schema is unexpected")
        for table in ("monitored_services", "monitoring_results", "incidents", "deployments"):
            if connection.execute(text(f"SELECT 1 FROM {table} LIMIT 1")).first():
                raise RuntimeError("Demo initialization refuses existing application data")
        connection.execute(text("CREATE TABLE demo_marker (marker VARCHAR(80) PRIMARY KEY)"))
        connection.execute(text("INSERT INTO demo_marker (marker) VALUES (:marker)"), {"marker": MARKER})
        from sqlalchemy.orm import Session
        with Session(bind=connection) as session:
            now = datetime.now(timezone.utc)
            services = [
                MonitoredService(name="DEMO - Storefront", target_url="https://example.com/", environment="production", check_interval_seconds=300, request_timeout_seconds=10, expected_status_code=200, is_active=True, description="Synthetic demonstration service"),
                MonitoredService(name="DEMO - Payments", target_url="https://example.org/", environment="staging", check_interval_seconds=300, request_timeout_seconds=10, expected_status_code=200, is_active=True, description="Synthetic demonstration service"),
            ]
            session.add_all(services); session.flush()
            for svc in services:
                for minutes in (1, 8, 20, 50, 120, 360, 1440, 4320, 10080, 30000):
                    failed = svc is services[1] and minutes in (1, 120, 1440)
                    session.add(MonitoringResult(service_id=svc.id, checked_at=now-timedelta(minutes=minutes), outcome="failure" if failed else "success", http_status_code=503 if failed else 200, response_time_ms=420.0 if failed else 145.0+minutes%80, error_category="unexpected_status" if failed else None, error_description="Synthetic unexpected status" if failed else None, trigger_type="manual", config_revision=1))
            session.add_all([
                Incident(service_id=services[1].id, started_at=now-timedelta(minutes=5), failure_reason="Synthetic unexpected status", config_revision=1),
                Incident(service_id=services[0].id, started_at=now-timedelta(hours=8), resolved_at=now-timedelta(hours=7), failure_reason="Synthetic timeout", config_revision=1),
                Deployment(service_id=services[0].id, version="demo-1.2", environment="production", outcome="success", notes="Synthetic demonstration record", created_at=now-timedelta(hours=2)),
                Deployment(service_id=services[1].id, version="demo-0.9", environment="staging", outcome="failure", notes="Synthetic demonstration record", created_at=now-timedelta(hours=4)),
            ])
            session.flush()


def main():
    import os
    import sys
    settings = get_settings()
    if not settings.demo_mode or not settings.demo_seed:
        raise SystemExit("Demo initialization requires explicit demo mode and seed configuration")
    if not os.environ.get("DATABASE_URL") or not settings.database_url.startswith("postgresql+psycopg://"):
        raise SystemExit("Demo initialization requires an explicit PostgreSQL database URL")
    db = Database(settings.database_url)
    try:
        if sys.argv[1:] == ["preflight"]:
            preflight(db.engine)
        elif sys.argv[1:] == ["seed"]:
            seed(db.engine)
        else:
            raise SystemExit("Expected preflight or seed")
    finally:
        db.dispose()


if __name__ == "__main__":
    main()
