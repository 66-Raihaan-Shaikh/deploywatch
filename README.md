# DeployWatch

DeployWatch is an application deployment and health monitoring platform for developers, DevOps engineers, and IT operations teams. This Day 1 foundation provides the service registry schema, health endpoints, a frontend application shell, and local container tooling. Scheduled checks, incidents, authentication, and analytics are intentionally not implemented yet.

## Architecture

- `backend/`: FastAPI API, SQLAlchemy models, Alembic migrations, and pytest suite.
- `frontend/`: React + TypeScript + Vite application with a responsive dark UI.
- PostgreSQL stores application data. The readiness endpoint checks its connectivity.
- In Docker Compose, Nginx serves the frontend and proxies `/api` requests to the backend.

See [architecture decisions](docs/architecture.md) for details.

## Prerequisites

- Windows 10/11 with PowerShell
- Python 3.12
- Node.js 20 LTS or newer
- PostgreSQL 16 (for local non-Docker use), or Docker Desktop with Compose

## Configuration

```powershell
Copy-Item .env.example .env
```

Set `DATABASE_URL` in `.env` if your local PostgreSQL settings differ. Do not commit `.env`.

## Run with Docker (recommended)

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open `http://localhost:5173`. The API is available at `http://localhost:8000` directly, and through the frontend at `/api`.
The published ports bind to loopback for local development.
The backend container applies the included Alembic migration before starting.

## Run locally on Windows

Start PostgreSQL 16 and create a database matching `DATABASE_URL`, then run:

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements-dev.txt
$env:DATABASE_URL = "postgresql+psycopg://deploywatch:change-me-for-local-use@localhost:5432/deploywatch"
Set-Location backend
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

In a second PowerShell window:

```powershell
Set-Location frontend
npm install
npm run dev
```

## API endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health/live` | Process liveness check; does not access the database. |
| `GET` | `/api/v1/health/ready` | Readiness check; verifies PostgreSQL connectivity. Returns `503` safely if unavailable. |

## Database migrations

From `backend/`, after activating the virtual environment and configuring `DATABASE_URL`:

```powershell
alembic upgrade head
```

Create future migrations with:

```powershell
alembic revision --autogenerate -m "describe change"
```

## Testing and verification

Backend tests use an isolated SQLite configuration and do not require PostgreSQL:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
```

Build the frontend production bundle:

```powershell
Set-Location frontend
npm run build
```

Validate the Compose configuration:

```powershell
docker compose config
```

## Current scope limits

The MonitoredService database model is included, but there are no management APIs or scheduled HTTP checks yet. Incident management, user authentication, notifications, and analytics remain future work.
