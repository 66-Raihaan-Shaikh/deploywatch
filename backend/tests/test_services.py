from unittest.mock import patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.services import create_service, delete_service, get_service, list_services, update_service
from app.db.base import Base
from app.main import create_app
from app.schemas.service import Environment, ServiceCreate, ServiceUpdate


@pytest.fixture
def session(tmp_path):
    app = create_app(f"sqlite+pysqlite:///{(tmp_path / 'test.sqlite').as_posix()}")
    Base.metadata.create_all(app.state.database.engine)
    with app.state.database.session_factory() as session:
        yield session
    app.state.database.dispose()


def test_service_crud_and_patch_semantics(session):
    service = create_service(ServiceCreate(name="  Example  ", target_url="https://example.com", description="initial"), session)
    assert service.name == "Example"
    assert get_service(service.id, session).description == "initial"
    updated = update_service(service.id, ServiceUpdate(description=None, environment="staging"), session)
    assert updated.description is None and updated.environment == "staging"
    assert updated.target_url == "https://example.com"
    with pytest.raises(HTTPException) as exc:
        update_service(service.id, ServiceUpdate(check_interval_seconds=30, request_timeout_seconds=30), session)
    assert exc.value.status_code == 422
    delete_service(service.id, session)
    with pytest.raises(HTTPException) as exc:
        get_service(service.id, session)
    assert exc.value.status_code == 404


def test_listing_pagination_and_filters(session):
    for name, env, active in [("one", "production", True), ("two", "staging", False), ("three", "production", True)]:
        create_service(ServiceCreate(name=name, target_url="https://example.com", environment=env, is_active=active), session)
    page = list_services(session, limit=1, offset=1, environment=Environment.production, is_active=True)
    assert page.total == 2 and [item.name for item in page.items] == ["three"]
    assert page.items[0].monitoring_status == "unknown"


@pytest.mark.parametrize("url", ["http://localhost", "http://127.0.0.1", "http://10.0.0.1", "http://169.254.169.254", "http://[::1]", "http://[::ffff:127.0.0.1]", "ftp://example.com", "https://user:pass@example.com", "http://127.1", "http://0x7f000001", "https://example.com:99999", "https://foo.local", "https://example.com\\@evil.com"])
def test_rejects_unsafe_targets(url):
    with pytest.raises(ValidationError):
        ServiceCreate(name="test", target_url=url)


@pytest.mark.parametrize("fields", [{}, {"name": "  ", "target_url": "https://example.com"}, {"name": "test", "target_url": "https://example.com", "check_interval_seconds": 29}, {"name": "test", "target_url": "https://example.com", "request_timeout_seconds": 30, "check_interval_seconds": 30}])
def test_invalid_create(fields):
    with pytest.raises(ValidationError):
        ServiceCreate(**fields)


def test_null_patch_rejected_except_description():
    with pytest.raises(ValidationError):
        ServiceUpdate(name=None)
    assert ServiceUpdate(description=None).model_dump(exclude_unset=True) == {"description": None}


def test_database_error_rolls_back_session(app):
    generator = app.state.database.get_session()
    session = next(generator)
    with patch.object(session, "rollback") as rollback:
        with pytest.raises(SQLAlchemyError):
            generator.throw(SQLAlchemyError("private details"))
        rollback.assert_called_once()
