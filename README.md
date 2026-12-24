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
| `POST` | `/api/v1/services` | Create a service (201). |
| `GET` | `/api/v1/services` | List services, with `limit` (1–100), `offset`, `environment` and `is_active` filters (200). |
| `GET` | `/api/v1/services/{id}` | Retrieve a service (200 or 404). |
| `PATCH` | `/api/v1/services/{id}` | Partially update a service (200 or 404). |
| `DELETE` | `/api/v1/services/{id}` | Delete a service (204 or 404). |

Invalid requests return 422. Database failures return a generic 503. The API is unauthenticated and intended only for local development; do not expose it publicly.

For example, in PowerShell with the stack running:

```powershell
$body = @{ name = 'Example'; target_url = 'https://example.com'; environment = 'staging'; check_interval_seconds = 60; request_timeout_seconds = 10; expected_status_code = 200 } | ConvertTo-Json
$service = Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/api/v1/services' -ContentType 'application/json' -Body $body
Invoke-RestMethod "http://localhost:5173/api/v1/services/$($service.id)"
Invoke-RestMethod -Method Patch -Uri "http://localhost:8000/api/v1/services/$($service.id)" -ContentType 'application/json' -Body '{"description":"Example service"}'
Invoke-WebRequest -Method Delete -Uri "http://localhost:8000/api/v1/services/$($service.id)"
```

Names are trimmed and must be 1–100 characters; descriptions are optional and at most 500 characters. Environment is `production`, `staging`, `development`, or `other`. Intervals are 30–3600 seconds, timeout is 1–30 seconds and shorter than the interval, and expected status is 100–599. PATCH accepts `null` only for description. Responses include UTC timestamps and monitoring status `unknown`; no checks are performed yet.

Targets must be HTTP or HTTPS URLs without credentials. Literal non-public, loopback, link-local, reserved, multicast and metadata IPs are rejected, as are localhost and ambiguous hosts. Registration does not resolve DNS or make requests. This validation alone does not prevent SSRF: future monitoring must validate DNS and IPs at connection time, prevent DNS rebinding, restrict redirects, and enforce outbound network controls.

## Database migrations

The additive migration `20261224_0002` adds the configuration fields with defaults for existing rows; it does not rewrite the original migration. From `backend/`, after activating the virtual environment and configuring `DATABASE_URL`:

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

Scheduled HTTP checks, incident management, user authentication, notifications, and analytics remain future work. Existing records created before service validation may require review before monitoring is enabled.

The outbound probe is not connected to an API or scheduler. Its security tests use local HTTP and HTTPS sockets and an ephemeral test CA; they do not make internet requests or change the system trust store. The tested HTTPX/httpcore versions connect to a validated numeric IP while preserving the original HTTP Host and TLS SNI/certificate hostname. DNS answers are all checked before connecting, redirects and environment proxies are disabled, and the response body is not consumed. Each probe uses a fresh client and closes its connection.

Probe timeouts are bounded at 30 seconds, including DNS and request processing; the default DNS timeout is three seconds. A wrapper closes the underlying socket if TLS negotiation is cancelled. It uses a private HTTPX/httpcore pool hook, so both versions are pinned and upgrades require rerunning the socket tests. System DNS calls can continue in background threads after cancellation, so a probe instance retains its limited DNS slot until the resolver finishes. Future monitoring must share a bounded probe instance and enforce total check concurrency. Application-level address checks do not replace network egress controls: Docker's default network provides no verified destination restrictions. Task 04B may integrate this transport only with those limitations carried forward; monitoring remains disabled here and no results are recorded.
