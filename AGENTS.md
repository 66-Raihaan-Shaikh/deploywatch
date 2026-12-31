# DeployWatch Engineering Guide

## Product and scope

DeployWatch is an application deployment and health-monitoring platform for engineering and operations teams. It supports service configuration, manual and opt-in scheduled monitoring, basic automatic incidents, manual deployment records, and operational health endpoints. External notifications, authentication, authorization, and advanced analytics are excluded unless explicitly added to scope.

## Architecture

- `backend/` is a Python 3.12 FastAPI service using SQLAlchemy 2.x and Alembic.
- `frontend/` is a React, TypeScript, Vite application. Keep it responsive, accessible, and dark-theme consistent.
- PostgreSQL 16 is the production database. Tests use an isolated SQLite database only where SQL compatibility permits.
- Docker Compose orchestrates PostgreSQL, the API, and the frontend. The frontend reverse-proxies `/api` to the backend in containers.
- Scheduled monitoring is disabled by default, requires the outbound enable flag and operator allowlist, and supports one worker and one replica. Manual and scheduled checks share the same security and concurrency controls.
- Eligible current-configuration failures create basic incidents; subsequent eligible successes resolve them. Deployment records are manual and do not execute releases or establish causation.
- API routes are versioned beneath `/api/v1`. Keep route handlers thin; place settings and database wiring in their respective modules.

## Coding standards

- Make the smallest coherent change and reuse existing modules before adding new ones.
- Use type annotations and clear names. Follow existing formatting and import conventions.
- Use SQLAlchemy 2.x declarative mappings and Alembic migrations for persistent schema changes. Never create production schema at application startup.
- Design API responses deliberately; do not expose stack traces, connection strings, credentials, or internal infrastructure details.
- Keep frontend components focused. Do not hardcode operational statistics or claim unavailable capabilities.

## Security and configuration

- Never commit secrets, credentials, private keys, `.env`, or generated local databases.
- Keep the interactive unauthenticated API bound to loopback. The separately configured public demo must remain server-enforced read-only with synthetic data and monitoring disabled. Do not enable outbound monitoring or scheduling without operator approval, modify the allowlist without authorization, or delete database volumes or user data.
- Read configuration from environment variables. Maintain `.env.example` with placeholders only.
- Validate externally supplied data before persistence. Use parameterized ORM or SQLAlchemy expressions; do not construct SQL from input.
- Health and error responses must be safe for public operational use.

## Testing and quality

- Add or update tests for changed backend behavior, including success and failure paths.
- Keep tests isolated: do not require a developer's PostgreSQL instance or real external service.
- Before handoff, run applicable backend tests, frontend production build, and `docker compose config`. Report actual results accurately.
- Keep CI aligned with the locally documented commands.

## Common commands (PowerShell)

```powershell
Push-Location backend
..\.venv\Scripts\python.exe -m pytest -q
# Set DATABASE_URL for the intended database before applying migrations.
alembic upgrade head
Pop-Location
Push-Location frontend
npm run build
npm test
Pop-Location
docker compose config
docker compose up --build
# If native Windows Vitest worker startup fails, from the repository root:
docker build --target build -t deploywatch-frontend-acceptance frontend
docker run --rm --network none deploywatch-frontend-acceptance npm test
```
