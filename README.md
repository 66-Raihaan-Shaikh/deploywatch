# DeployWatch

DeployWatch is an application deployment and health monitoring platform for developers, DevOps engineers, and IT operations teams. It provides service management, manual HTTP checks, health endpoints, a frontend application shell, and local container tooling. Scheduled checks, incidents, authentication, and analytics are intentionally not implemented yet.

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
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Set `DATABASE_URL` in `.env` if your local PostgreSQL settings differ. Do not commit `.env`.

## Run with Docker (recommended)

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build
```

Open `http://localhost:5173`. The API is available at `http://localhost:8000` directly, and through the frontend at `/api`.
The published ports bind to loopback for local development.
The backend container applies the included Alembic migration before starting.

## Run locally on Windows

Start PostgreSQL 16 and create a database matching `DATABASE_URL`, then run:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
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
| `POST` | `/api/v1/services/{id}/check` | Run and persist one manual check (200, including target failures). |
| `GET` | `/api/v1/services/{id}/checks` | Newest-first history, with bounded `limit` and `offset` (200). |
| `GET` | `/api/v1/services/{id}/summary` | Observation summary for `hours` (1–720, default 24). |
| `GET` | `/api/v1/monitoring/summary` | Aggregate observation and current service counts for `hours` (1–720, default 24). |

Invalid requests return 422. Database failures return a generic 503. The API is unauthenticated and intended only for local development; do not expose it publicly.

For example, in PowerShell with the stack running:

```powershell
$body = @{ name = 'Example'; target_url = 'https://example.com'; environment = 'staging'; check_interval_seconds = 60; request_timeout_seconds = 10; expected_status_code = 200 } | ConvertTo-Json
$service = Invoke-RestMethod -Method Post -Uri 'http://localhost:8000/api/v1/services' -ContentType 'application/json' -Body $body
Invoke-RestMethod "http://localhost:5173/api/v1/services/$($service.id)"
Invoke-RestMethod -Method Patch -Uri "http://localhost:8000/api/v1/services/$($service.id)" -ContentType 'application/json' -Body '{"description":"Example service"}'
Invoke-WebRequest -Method Delete -Uri "http://localhost:8000/api/v1/services/$($service.id)"
```

Names are trimmed and must be 1–100 characters; descriptions are optional and at most 500 characters. Environment is `production`, `staging`, `development`, or `other`. Intervals are 30–3600 seconds, timeout is 1–30 seconds and shorter than the interval, and expected status is 100–599. PATCH accepts `null` only for description. Responses include UTC timestamps and the current monitoring status.

Targets must be HTTP or HTTPS URLs without credentials. Literal non-public, loopback, link-local, reserved, multicast and metadata IPs are rejected, as are localhost and ambiguous hosts. Registration does not resolve DNS or make requests. This validation alone does not prevent SSRF: future monitoring must validate DNS and IPs at connection time, prevent DNS rebinding, restrict redirects, and enforce outbound network controls.

## Database migrations

Migration `20261224_0003` adds monitoring history and a configuration revision. Earlier migrations are unchanged. Deleting a service cascades to its check history. History has no automatic retention limit yet. From `backend/`, after activating the virtual environment and configuring `DATABASE_URL`:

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

Scheduled HTTP checks, incident management, user authentication, notifications, and advanced analytics remain future work. Existing records created before service validation may require review before monitoring is enabled.

## Manual monitoring

Outbound checks default to disabled. A local operator must explicitly set `MONITORING_ENABLED=true` and `MONITORING_ALLOWED_HOSTS` to a comma-separated list of exact, approved hostnames. No wildcards or API override are supported. The allowlist does not bypass destination validation. For example, after reviewing a service target, use a separate PowerShell session from the repository root:

```powershell
$env:MONITORING_ENABLED = 'true'
$env:MONITORING_ALLOWED_HOSTS = 'example.com'
docker compose up -d --no-deps backend
# Replace 123 with an existing active service ID whose target host is example.com.
Invoke-RestMethod -Method Post 'http://localhost:8000/api/v1/services/123/check'
Invoke-RestMethod 'http://localhost:5173/api/v1/services/123/checks?limit=10'
Invoke-RestMethod 'http://localhost:8000/api/v1/services/123/summary?hours=24'
Invoke-RestMethod 'http://localhost:8000/api/v1/monitoring/summary?hours=24'
# Restore the disabled default for this Compose invocation.
$env:MONITORING_ENABLED = 'false'
docker compose up -d --no-deps backend
```

Checks for unknown services return 404; paused or already-running checks return 409; unapproved hosts return 403; capacity or per-service rate limits return 429; and disabled monitoring or a database failure returns 503. A completed check with a target failure still returns 200 with a persisted failure result. Capacity is four checks per process and the same service has a five-second minimum spacing between completed checks. These limits are process-local: use exactly one backend worker and one replica. There is no scheduler in this milestone.

An active service is `unknown` until a valid observation, `up` after a successful observation, or `down` after a target failure; inactive services are `paused`. Policy-blocked or internal errors are reported as the latest outcome but do not change the most recent valid status. Results carry a configuration revision: changing the target, timeout, expected status, or active flag makes previous observations stale for current status. Latest-check fields can refer to an older revision; `latest_check_is_current` identifies that case. No time-based expiry is applied yet, so current status may remain old until another check occurs.

Summaries default to the past 24 hours, bounded to 1–720 hours. Total checks include all outcomes; successes and failures count eligible target observations. Observed uptime is successes divided by eligible observations, not continuous availability. Average response time uses measured durations for those eligible observations, including failed attempts when available. Historical summary statistics include observations of previous configurations. Uptime and average response time are null when there are no eligible measurements.

The secure probe's tests use local HTTP and HTTPS sockets and an ephemeral test CA; they do not make internet requests or change the system trust store. The tested HTTPX/httpcore versions connect to a validated numeric IP while preserving the original HTTP Host and TLS SNI/certificate hostname. DNS answers are all checked before connecting, redirects and environment proxies are disabled, and the response body is not consumed. Each probe uses a fresh client and closes its connection.

Probe timeouts are bounded at 30 seconds, including DNS and request processing; the default DNS timeout is three seconds. A wrapper closes the underlying socket if TLS negotiation is cancelled. It uses a private HTTPX/httpcore pool hook, so both versions are pinned and upgrades require rerunning the socket tests. System DNS calls can continue in background threads after cancellation, so the shared probe retains its limited DNS slot until the resolver finishes. Application-level address checks do not replace network egress controls: Docker's default network provides no verified destination restrictions.
