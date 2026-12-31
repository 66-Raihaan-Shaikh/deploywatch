from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select

from app.api.v1.services import SessionDependency
from app.models import Deployment, Incident, MonitoredService
from app.schemas.service import Environment

router = APIRouter(tags=["incidents and deployments"])


class DeploymentCreate(BaseModel):
    service_id: int = Field(gt=0)
    version: str = Field(min_length=1, max_length=200)
    environment: Environment
    outcome: Literal["success", "failure", "in_progress"]
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("version")
    @classmethod
    def clean_version(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Version is required")
        return value


class DeploymentResponse(DeploymentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime
    service_name: str


class IncidentResponse(BaseModel):
    id: int
    service_id: int
    service_name: str
    started_at: datetime
    resolved_at: datetime | None
    failure_reason: str | None
    config_revision: int


@router.get("/incidents", response_model=list[IncidentResponse])
def incidents(session: SessionDependency, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    rows = session.execute(select(Incident, MonitoredService.name).join(MonitoredService).order_by(Incident.started_at.desc(), Incident.id.desc()).offset(offset).limit(limit)).all()
    return [IncidentResponse(id=i.id, service_id=i.service_id, service_name=name, started_at=i.started_at,
                             resolved_at=i.resolved_at, failure_reason=i.failure_reason, config_revision=i.config_revision) for i, name in rows]


class EventOverview(BaseModel):
    active_incidents: int
    open_incidents: list[IncidentResponse]
    recent_recoveries: list[IncidentResponse]
    recent_deployments: list[DeploymentResponse]


@router.get("/events/overview", response_model=EventOverview)
def event_overview(session: SessionDependency):
    def incident_rows(condition, ordering):
        rows = session.execute(select(Incident, MonitoredService.name).join(MonitoredService).where(condition).order_by(ordering, Incident.id.desc()).limit(5)).all()
        return [IncidentResponse(id=i.id, service_id=i.service_id, service_name=name, started_at=i.started_at,
                resolved_at=i.resolved_at, failure_reason=i.failure_reason, config_revision=i.config_revision) for i, name in rows]
    count = session.scalar(select(func.count()).select_from(Incident).where(Incident.resolved_at.is_(None))) or 0
    rows = session.execute(select(Deployment, MonitoredService.name).join(MonitoredService).order_by(Deployment.created_at.desc(), Deployment.id.desc()).limit(5)).all()
    return EventOverview(active_incidents=count,
        open_incidents=incident_rows(Incident.resolved_at.is_(None), Incident.started_at.desc()),
        recent_recoveries=incident_rows(Incident.resolved_at.is_not(None), Incident.resolved_at.desc()),
        recent_deployments=[DeploymentResponse.model_validate({**d.__dict__, "service_name": name}) for d, name in rows])


@router.get("/deployments", response_model=list[DeploymentResponse])
def deployments(session: SessionDependency, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), service_id: int | None = Query(None, gt=0)):
    query = select(Deployment, MonitoredService.name).join(MonitoredService)
    if service_id is not None:
        query = query.where(Deployment.service_id == service_id)
    rows = session.execute(query.order_by(Deployment.created_at.desc(), Deployment.id.desc()).offset(offset).limit(limit)).all()
    return [DeploymentResponse.model_validate({**d.__dict__, "service_name": name}) for d, name in rows]


@router.post("/deployments", response_model=DeploymentResponse, status_code=status.HTTP_201_CREATED)
def create_deployment(payload: DeploymentCreate, session: SessionDependency):
    service = session.get(MonitoredService, payload.service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")
    deployment = Deployment(**payload.model_dump(), created_at=datetime.now(timezone.utc))
    session.add(deployment)
    session.commit()
    session.refresh(deployment)
    return DeploymentResponse.model_validate({**deployment.__dict__, "service_name": service.name})
