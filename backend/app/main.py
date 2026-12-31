from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import anyio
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
        if settings.demo_mode:
            from app.demo_seed import preflight
            if not preflight(database.engine):
                raise RuntimeError("Demo database has not been initialized")
        application.state.scheduler.start()
        try:
            yield
        finally:
            await application.state.scheduler.stop()
            application.state.database.dispose()

    application = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    if settings.demo_mode:
        limiter = anyio.CapacityLimiter(32)

        @application.middleware("http")
        async def demo_guard(request: Request, call_next):
            if request.method not in ("GET", "HEAD"):
                return JSONResponse(status_code=403, content={"detail": "Demonstration is read-only"})
            if len(request.scope.get("query_string", b"")) > 2048:
                return JSONResponse(status_code=414, content={"detail": "Request too long"})
            content_length = request.headers.get("content-length", "0")
            if not content_length.isascii() or not content_length.isdigit() or len(content_length) > 5 or int(content_length) > 4096:
                return JSONResponse(status_code=413, content={"detail": "Request too large"})
            try:
                limiter.acquire_nowait()
            except anyio.WouldBlock:
                return JSONResponse(status_code=503, content={"detail": "Demonstration capacity reached"})
            try:
                response = await call_next(request)
                response.headers["X-Content-Type-Options"] = "nosniff"
                return response
            finally:
                limiter.release()

    @application.get("/api/v1/demo", tags=["health"])
    def demo_status():
        return {"demo_mode": settings.demo_mode}
    application.state.database = database
    application.state.monitoring = MonitoringExecutor(database, settings.monitoring_enabled, settings.monitoring_allowed_hosts)
    application.state.scheduler = MonitoringScheduler(database, application.state.monitoring, settings)
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(services_router, prefix="/api/v1")
    application.include_router(monitoring_router, prefix="/api/v1")
    application.include_router(events_router, prefix="/api/v1")

    if settings.demo_mode:
        static_root = Path(__file__).resolve().parent / "static"
        if static_root.is_dir():
            application.mount("/assets", StaticFiles(directory=static_root / "assets"), name="assets")

            @application.get("/{path:path}", include_in_schema=False)
            def spa(path: str):
                if path == "api" or path.startswith("api/") or "." in path:
                    return JSONResponse(status_code=404, content={"detail": "Not found"})
                return FileResponse(static_root / "index.html")

    @application.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})

    return application


app = create_app()
