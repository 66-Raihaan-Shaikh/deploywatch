from collections.abc import Generator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import MonitoredService
from app.monitoring.queries import decorate_services
from app.schemas.service import Environment, ServiceCreate, ServiceList, ServiceResponse, ServiceUpdate

router = APIRouter(prefix="/services", tags=["services"])


def get_session(request: Request) -> Generator[Session, None, None]:
    yield from request.app.state.database.get_session()


SessionDependency = Annotated[Session, Depends(get_session)]


def find_service(session: Session, service_id: int) -> MonitoredService:
    service = session.get(MonitoredService, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")
    return service


@router.post("", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
def create_service(payload: ServiceCreate, session: SessionDependency):
    service = MonitoredService(**payload.model_dump())
    session.add(service)
    session.commit()
    session.refresh(service)
    decorate_services(session, [service])
    return service


@router.get("", response_model=ServiceList)
def list_services(session: SessionDependency, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), environment: Environment | None = None, is_active: bool | None = None):
    filters = []
    if environment is not None:
        filters.append(MonitoredService.environment == environment.value)
    if is_active is not None:
        filters.append(MonitoredService.is_active == is_active)
    total = session.scalar(select(func.count()).select_from(MonitoredService).where(*filters))
    items = session.scalars(select(MonitoredService).where(*filters).order_by(MonitoredService.id).offset(offset).limit(limit)).all()
    decorate_services(session, items)
    return ServiceList(items=[ServiceResponse.model_validate(item) for item in items], total=total or 0, limit=limit, offset=offset)


@router.get("/{service_id}", response_model=ServiceResponse)
def get_service(service_id: int, session: SessionDependency):
    return decorate_services(session, [find_service(session, service_id)])[0]


@router.patch("/{service_id}", response_model=ServiceResponse)
def update_service(service_id: int, payload: ServiceUpdate, session: SessionDependency):
    service = find_service(session, service_id)
    changes = payload.model_dump(exclude_unset=True)
    interval = changes.get("check_interval_seconds", service.check_interval_seconds)
    timeout = changes.get("request_timeout_seconds", service.request_timeout_seconds)
    if timeout >= interval:
        raise HTTPException(status_code=422, detail="Request timeout must be less than check interval")
    material = {"target_url", "request_timeout_seconds", "expected_status_code", "is_active"}
    if any(key in changes and getattr(service, key) != changes[key] for key in material):
        service.monitoring_revision = MonitoredService.monitoring_revision + 1
    for key, value in changes.items():
        setattr(service, key, value)
    session.commit()
    session.refresh(service)
    decorate_services(session, [service])
    return service


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_service(service_id: int, session: SessionDependency):
    service = find_service(session, service_id)
    session.delete(service)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
