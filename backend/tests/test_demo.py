import asyncio
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, text

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.demo_seed import preflight, seed
from app.main import create_app


def test_demo_settings_fail_closed_and_normalize_url():
    assert not Settings(_env_file=None).demo_mode
    assert Settings(_env_file=None, database_url="postgres://u:p@db/name").database_url.startswith("postgresql+psycopg://")
    for kwargs in ({"monitoring_enabled": True}, {"monitoring_scheduler_enabled": True}, {"monitoring_allowed_hosts": "example.com"}):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, demo_mode=True, **kwargs)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, demo_seed=True)


def test_seed_is_idempotent_and_rejects_existing_data(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'demo.db').as_posix()}")
    assert preflight(engine) is False
    Base.metadata.create_all(engine)
    with engine.begin() as c:
        c.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32))"))
    seed(engine)
    seed(engine)
    assert preflight(engine) is True
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM monitored_services")).scalar_one() == 2
        assert c.execute(text("SELECT count(*) FROM monitoring_results")).scalar_one() == 20
    with engine.begin() as c:
        c.execute(text("UPDATE monitored_services SET description='unexpected'"))
    with pytest.raises(RuntimeError):
        preflight(engine)
    with engine.begin() as c:
        c.execute(text("UPDATE monitored_services SET description='Synthetic demonstration service'"))
    with engine.begin() as c:
        c.execute(text("CREATE TABLE unrelated_data (id INTEGER)"))
    with pytest.raises(RuntimeError):
        preflight(engine)
    other = create_engine(f"sqlite:///{(tmp_path / 'other.db').as_posix()}")
    with other.begin() as c:
        c.execute(text("CREATE TABLE user_data (id INTEGER)"))
    with pytest.raises(RuntimeError):
        preflight(other)
    engine.dispose(); other.dispose()


@pytest.mark.anyio
async def test_demo_blocks_writes_and_allows_reads(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("MONITORING_ENABLED", "false")
    monkeypatch.setenv("MONITORING_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("MONITORING_ALLOWED_HOSTS", "")
    get_settings.cache_clear()
    app = create_app(f"sqlite:///{(tmp_path / 'api.db').as_posix()}")
    Base.metadata.create_all(app.state.database.engine)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/api/v1/demo")).json() == {"demo_mode": True}
        assert (await client.get("/api/v1/services")).status_code == 200
        assert (await client.get("/api/v1/health/live")).status_code == 200
        assert (await client.get("/api/v1/services?" + "a" * 2049)).status_code == 414
        assert (await client.get("/api/v1/services", headers={"content-length": "5000"})).status_code == 413
        for method, path in (("POST", "/api/v1/services"), ("PATCH", "/api/v1/services/1"), ("DELETE", "/api/v1/services/1"), ("POST", "/api/v1/services/1/check"), ("PUT", "/anything")):
            assert (await client.request(method, path)).status_code == 403
        assert (await client.get("/api/v1/does-not-exist")).status_code == 404
    app.state.database.dispose()
    get_settings.cache_clear()


@pytest.mark.anyio
async def test_demo_serves_assets_and_spa_without_masking_api(monkeypatch, tmp_path):
    import app.main as main_module
    static = tmp_path / "app" / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>demo</html>", encoding="utf-8")
    (static / "assets" / "app.js").write_text("demo", encoding="utf-8")
    monkeypatch.setattr(main_module, "__file__", str(tmp_path / "app" / "main.py"))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("MONITORING_ENABLED", "false")
    monkeypatch.setenv("MONITORING_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("MONITORING_ALLOWED_HOSTS", "")
    get_settings.cache_clear()
    app = create_app(f"sqlite:///{(tmp_path / 'spa.db').as_posix()}")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/services/42")).text == "<html>demo</html>"
        assert (await client.get("/assets/app.js")).text == "demo"
        assert (await client.get("/api/v1/missing")).status_code == 404
        assert (await client.get("/assets/missing.js")).status_code == 404
    app.state.database.dispose()
    get_settings.cache_clear()


@pytest.fixture
def anyio_backend():
    return "asyncio"
