from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.health import router as health_router
from app.api.v1.services import router as services_router
from app.api.v1.monitoring import router as monitoring_router
from app.api.v1.events import router as events_router
from app.core.config import get_settings
from app.db.database import Database
from app.monitoring.execution import MonitoringExecutor
from app.monitoring.scheduler import MonitoringScheduler


def create_app(database_url: str | None = None) -> FastAPI:
    settings = get_settings()
    database = Database(database_url or settings.database_url)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.scheduler.start()
        try:
            yield
        finally:
            await application.state.scheduler.stop()
            application.state.database.dispose()

    application = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    application.state.database = database
    application.state.monitoring = MonitoringExecutor(database, settings.monitoring_enabled, settings.monitoring_allowed_hosts)
    application.state.scheduler = MonitoringScheduler(database, application.state.monitoring, settings)
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(services_router, prefix="/api/v1")
    application.include_router(monitoring_router, prefix="/api/v1")
    application.include_router(events_router, prefix="/api/v1")

    @application.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})

    return application


app = create_app()
