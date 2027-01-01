# DeployWatch

**An operations workspace for monitoring HTTP services and recording deployments.**

**[Open the public Render demo](https://deploywatch-demo-qr8e.onrender.com).** The hosted demo is read-only and displays clearly labelled synthetic demonstration data; monitoring and scheduling are disabled. The free service may sleep when inactive. The full interactive application remains available through the local setup below. The API is unauthenticated and the project is not production-ready.

DeployWatch is an application deployment and health monitoring platform for developers, DevOps engineers, and IT operations teams. It provides service management, manual and optional scheduled HTTP checks, basic automatic incidents, manually recorded deployments, health endpoints, a responsive operations workspace, and local container tooling. Its interactive installation is a local-development MVP.

## Problem and solution

Service owners need a clear way to see whether an endpoint responds as expected, investigate failures and place release records alongside monitoring history. DeployWatch brings service configuration, sampled HTTP observations, basic incident tracking and manual deployment records into one local workspace. It does not infer that a deployment caused an incident.

## Core features

- Service registration, configuration, pause/resume and deletion.
- Opt-in manual and scheduled checks with persisted results, sampled availability and response-time charts.
- Automatic basic incidents for eligible failures and recoveries; policy blocks and internal errors do not count as target downtime.
- Manual deployment records, service-specific release history and recent activity.
- Read-only operational settings, scheduler status and API/database health.

## Technology

Python 3.12, FastAPI, SQLAlchemy, Alembic, HTTPX and PostgreSQL 16; React, TypeScript, Vite, Recharts and Nginx; Docker Compose, Pytest, Vitest and GitHub Actions.

## Architecture

For the separate read-only synthetic cloud demonstration, see [cloud demo deployment](docs/deployment-demo.md). The interactive local application remains the default.

- `backend/`: FastAPI API, SQLAlchemy models, Alembic migrations, and pytest suite.
- `frontend/`: React + TypeScript + Vite application with a responsive dark UI.
- PostgreSQL stores application data. The readiness endpoint checks its connectivity.
- In Docker Compose, Nginx serves the frontend and proxies `/api` requests to the backend.

See [architecture decisions](docs/architecture.md) for details.

## Repository structure

- `backend/app/`: API, models, monitoring executor and scheduler.
- `backend/alembic/` and `backend/tests/`: database migrations and backend tests.
- `frontend/src/` and `frontend/src/test/`: application pages, components and frontend tests.
- `docs/`: architecture, submission notes, screenshots and the sanitized evidence index.
- `compose.yaml` and `.github/workflows/`: local orchestration and configured CI.

## Prerequisites

- Windows 10/11 with PowerShell
- Python 3.12
- Node.js 22.13 or newer
- PostgreSQL 16 (for local non-Docker use), or Docker Desktop with Compose

## Configuration

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Before first startup, edit `.env`: replace the example `POSTGRES_PASSWORD` with a unique local password and set the matching password in `DATABASE_URL`. The URL must use the Compose host `db`; percent-encode any characters that require URL encoding. Keep the database name and user consistent. Do not commit `.env`. If a database volume already exists, changing these values does not change that database's credentials.

## Run with Docker (recommended)

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up --build
```

Open `http://localhost:5173`. The API is available at `http://localhost:8000` directly, and through the frontend at `/api`.
Swagger documentation is available at `http://localhost:8000/docs`.
The published ports bind to loopback for local development.
The backend container applies the included Alembic migration before starting.

To stop the local stack without removing its database volume, run `docker compose stop` from the repository root. Start it again with `docker compose start`. Do not use `docker compose down -v` if you want to preserve database data.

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
npm ci
npm run dev
```

The Vite development server proxies `/api` to the local backend. The production Nginx container serves the React app and proxies the same paths to the backend; client requests do not embed a backend host.

## Operations workspace

The React and TypeScript frontend has routed Overview, Services, Incidents, Deployments, and read-only Settings pages. The Overview uses the real 24-hour summary and service list; a dash means no measurement is available. Stale service observations are labelled separately from current availability.

In Services, add or edit a service with its name, HTTP(S) target, optional description, environment, interval, timeout, expected status, and active state. Pause or resume through the row actions. Deletion requires confirmation and removes the service's monitoring history. Environment and active-state filters use the API; the search field filters only the currently loaded page. Registering a service does not approve its target hostname or enable outbound checks.

The interface uses CSS variables for the dark canvas, surfaces, borders, status colors, and teal accent. Components are organized under `frontend/src/components`, routed screens under `pages`, shared request types under `types`, and the same-origin client under `api`. Settings exposes operational status only; monitoring and its allowlist remain operator-controlled environment settings.

To rebuild only the frontend container after changes:

```powershell
docker compose up --build -d --no-deps frontend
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
| `GET` | `/api/v1/monitoring/scheduler/status` | Read-only scheduler state and safe operational settings. |
| `GET` | `/api/v1/incidents` | Newest incident records, bounded limit and offset. |
| `GET`, `POST` | `/api/v1/deployments` | List or manually record deployments (201 on creation). |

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

Targets must be HTTP or HTTPS URLs without credentials. Literal non-public, loopback, link-local, reserved, multicast and metadata IPs are rejected, as are localhost and ambiguous hosts. Registration does not resolve DNS or make requests. Registration validation alone does not prevent SSRF: the monitoring transport also validates DNS answers and pins connections to a validated IP, while retaining TLS hostname verification and disabling redirects. Network-level egress enforcement remains necessary and has not been verified.

## Database migrations

Migration `20261224_0003` adds monitoring history and a configuration revision; `20261224_0004` permits the scheduled trigger; `20261231_0005` adds incident and deployment records. Earlier migrations are unchanged. Deleting a service cascades to its checks, incidents and deployments. From `backend/`, after activating the virtual environment and configuring `DATABASE_URL`:

```powershell
alembic upgrade head
```

Create future migrations with:

```powershell
alembic revision --autogenerate -m "describe change"
```

## Testing and verification

Task 08 reported **99 backend tests** and **33 frontend tests** passing (the frontend suite ran in a network-isolated Linux container), plus a successful TypeScript/production build and Compose configuration validation. PostgreSQL migration `20261231_0005` was applied and the three containers were healthy. These are recorded results, not a new test run.

The project owner reported a real Example Website manual-monitoring session with 11 checks: 9 successful and 2 failed, 81.8% sampled observed uptime and 357.1 ms average response time in the selected window. These are historical observations, not guaranteed current values or continuous uptime. The owner also confirmed a manually recorded deployment and persistence after refresh. Incident transitions and scheduler behavior have automated coverage; live end-to-end scheduled monitoring was not verified in the final integrated session.

Backend tests use an isolated SQLite configuration and do not require PostgreSQL:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
```

Build the frontend production bundle:

```powershell
Set-Location frontend
npm ci
npm test
npm run typecheck
npm run build
```

Validate the Compose configuration:

```powershell
docker compose config
```

## Current scope limits

Monitoring charts, history, basic incidents and manual deployment records are implemented. Authentication, authorization, external notifications, CI/CD integration, rollback and advanced analytics are not implemented. Existing records created before service validation may require review before monitoring is enabled.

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

Checks for unknown services return 404; paused or already-running checks return 409; unapproved hosts return 403; capacity or per-service rate limits return 429; and disabled monitoring or a database failure returns 503. A completed check with a target failure still returns 200 with a persisted failure result. Capacity is four checks per process and the same service has a five-second minimum spacing between completed checks. These limits are process-local: use exactly one backend worker and one replica.

The service details page disables duplicate submissions during a manual check and waits five seconds after a completed result before allowing another. A 429 may indicate either capacity or spacing; the interface does not infer a service-specific cooldown from it. Check outcomes are shown separately from API errors. The result does not store the expected-status snapshot, so an unexpected-status message reports the observed status without claiming which expected value was used.

An active service is `unknown` until a valid observation, `up` after a successful observation, or `down` after a target failure; inactive services are `paused`. Policy-blocked or internal errors are reported as the latest outcome but do not change the most recent valid status. Results carry a configuration revision: changing the target, timeout, expected status, or active flag makes previous observations stale for current status. Latest-check fields can refer to an older revision; `latest_check_is_current` identifies that case. `monitoring_is_stale` is true when the latest eligible current-revision observation is older than the greater of three intervals or 120 seconds; it is null for paused or unknown services. The aggregate `stale_services` count is a subset of up/down counts. A frontend should label stale up/down values as past observations, not confirmed current availability.

Summaries default to the past 24 hours, bounded to 1–720 hours. Total checks include all outcomes; successes and failures count eligible target observations. Observed uptime is successes divided by eligible observations, not continuous availability. Average response time uses measured durations for those eligible observations, including failed attempts when available. Historical summary statistics include observations of previous configurations. Uptime and average response time are null when there are no eligible measurements.

The secure probe's tests use local HTTP and HTTPS sockets and an ephemeral test CA; they do not make internet requests or change the system trust store. The tested HTTPX/httpcore versions connect to a validated numeric IP while preserving the original HTTP Host and TLS SNI/certificate hostname. DNS answers are all checked before connecting, redirects and environment proxies are disabled, and the response body is not consumed. Each probe uses a fresh client and closes its connection.

Probe timeouts are bounded at 30 seconds, including DNS and request processing; the default DNS timeout is three seconds. A wrapper closes the underlying socket if TLS negotiation is cancelled. It uses a private HTTPX/httpcore pool hook, so both versions are pinned and upgrades require rerunning the socket tests. System DNS calls can continue in background threads after cancellation, so the shared probe retains its limited DNS slot until the resolver finishes. Application-level address checks do not replace network egress controls: Docker's default network provides no verified destination restrictions.

## Scheduled monitoring

The scheduler is disabled by default. It runs only when `MONITORING_ENABLED=true`, `MONITORING_SCHEDULER_ENABLED=true`, and `MONITORING_ALLOWED_HOSTS` is nonempty. `MONITORING_SCHEDULER_POLL_SECONDS` defaults to 5 (range 1–60), and `MONITORING_RESULT_RETENTION_DAYS` defaults to 30 (range 1–3650). These settings do not change the allowlist or network validation.

For an approved example service, from the repository root in PowerShell:

```powershell
$env:MONITORING_ENABLED = 'true'
$env:MONITORING_SCHEDULER_ENABLED = 'true'
$env:MONITORING_ALLOWED_HOSTS = 'example.com'
docker compose up -d --no-deps --wait backend
$body = @{ name = 'Scheduled example'; target_url = 'https://example.com/'; check_interval_seconds = 60 } | ConvertTo-Json
$service = Invoke-RestMethod -Method Post 'http://localhost:8000/api/v1/services' -ContentType 'application/json' -Body $body
Invoke-RestMethod 'http://localhost:5173/api/v1/monitoring/scheduler/status'
Invoke-RestMethod "http://localhost:8000/api/v1/services/$($service.id)/checks"
# After verification, delete only the example service and restore disabled defaults.
Invoke-WebRequest -Method Delete "http://localhost:8000/api/v1/services/$($service.id)"
$env:MONITORING_SCHEDULER_ENABLED = 'false'
$env:MONITORING_ENABLED = 'false'
$env:MONITORING_ALLOWED_HOSTS = ''
docker compose up -d --no-deps --wait backend
```

At startup and on each poll, the scheduler scans a round-robin page of at most 32 active services and dispatches at most two due checks, within the shared four-check limit. A new service or a new configuration revision becomes due promptly, subject to the five-second spacing and capacity. A check is next due one configured interval after the last completed check for that revision; recent manual checks count. Interval edits recalculate from that last check. Paused and unapproved services are skipped. Resuming or changing a material configuration creates a new revision; old in-flight results remain historical. Missed intervals are coalesced into a single current check after restart, not replayed.

Database failures back off up to 60 seconds and the loop retries. On shutdown it cancels scheduled work and waits up to five seconds; synchronous database work and system DNS resolver threads cannot be forcibly stopped and may outlive that grace period. Use one worker and one replica: coordination is process-local. The scheduler status endpoint reports disabled, running, or degraded state without exposing target details.

While the scheduler is running, retention cleanup starts after one hour and runs at most once per hour. Each pass deletes at most 100 results older than the configured retention period, while retaining the latest eligible observation for each current service revision. Recent results and service configuration are preserved. Older summary totals can shrink as history expires; no cleanup runs while the scheduler is disabled.

## Monitoring dashboard

The Overview shows current inventory, last-known states, scheduler state, recent persisted activity and response-time history. Select one hour, six hours, 24 hours, seven days or 30 days for historical metrics. Service names open `/services/:id`, where configuration, sampled availability, response-time history and paginated check results are available. Refresh reloads data without performing a check. Run check is an explicit action and requires outbound monitoring and an approved hostname; it never changes operator settings. A completed check with a target failure is displayed as a result, not an API error.

`GET /api/v1/monitoring/timeseries?hours=24&service_id=123` returns 48 time buckets (omit `service_id` for all services); `hours` is bounded to 1–720. Each latency is the mean of measured success/failure observations in that bucket, weighted per check; null means no measurement. Buckets report counts for successes, failures, policy blocks and internal errors. Availability blocks represent sampled checks, with failure taking display priority over policy blocks, internal errors and then success; they do not describe continuous availability. `/api/v1/monitoring/recent?limit=10` returns at most 50 newest checks. Check history marks whether each configuration revision is current. Historical results can include prior configurations and retention can remove older records. The final chart bucket may be incomplete. Current up/down totals include stale last-known observations, which are reported separately.

```powershell
Invoke-RestMethod 'http://localhost:5173/api/v1/monitoring/timeseries?hours=24'
Invoke-RestMethod 'http://localhost:5173/api/v1/monitoring/recent?limit=10'
Set-Location frontend
npm test
npm run typecheck
npm run build
Set-Location ..
docker compose up --build -d --no-deps frontend
```

The dashboard uses Recharts and manual data refresh; the connectivity indicator refreshes separately. No monitoring is automatically enabled.

## Incidents and deployments

Overview shows the actual count of open incidents, up to five open incidents, five recent recoveries and five recent deployments. These are current/recent records independent of the selected monitoring time window. Service details show the five latest deployments for that service. Deployment timing and outcome do not establish incident causation.

An eligible current-configuration failed check opens an incident; later failures do not create duplicate open incidents. A successful current-configuration check resolves it. Policy blocks and internal errors do not imply downtime, and late results for an obsolete configuration do not change incidents. An open incident remains open through a configuration change or pause until a valid subsequent success. Incidents are not generated retrospectively from older checks.

Use **Incidents** to inspect open and resolved records. Use **Deployments** to choose a service, enter a version or commit, environment, outcome and optional notes, then record it. Records are manual and do not trigger deployment or imply causation. The service selector currently shows the first 100 services. Both lists are paginated. Removing a service also removes its incidents and deployment records.

### Demonstration walkthrough

1. Open Overview and explain that empty or stale measurements do not imply uptime.
2. Register a service on Services; its initial state is unknown.
3. Open its details to review actual monitoring history and charts. Checks require an operator-approved hostname and opt-in monitoring.
4. Show Incidents for actual recorded failures and recoveries.
5. Record a release on Deployments and show its history.
6. Open Settings to show monitoring and scheduler status. Capture screenshots locally using the browser or operating system screenshot tool; avoid sensitive data.

Future improvements include authentication, network-level egress controls, scheduled-monitoring UAT, richer incident workflows and CI/CD integration. The API is unauthenticated and must remain loopback-only.

Frontend tests require a compatible Node release (the project specifies Node 22.13 or newer) and the dependencies from `npm ci`. Run `npm test` from `frontend`. Vitest uses one isolated threads worker. Both forks and threads have intermittently timed out during worker startup on Windows; the underlying cause is not yet established. In Vitest 5.1.2 the startup deadline includes loading and setting up jsdom, before the test setup file and application test module run. A minimal Vitest test reproduced the timeout with jsdom but passed with the Node environment, without importing the application. Low available memory or slow dependency loading may contribute, but has not been proven to cause the timeout. If a timeout occurs, inspect available memory and disk activity and avoid running other resource-intensive work simultaneously; do not disable security software.

If the local worker still fails to start, Docker Desktop provides a separate Linux test environment using the same lockfile and test suite. From the repository root:

```powershell
docker build --target build -t deploywatch-frontend-acceptance frontend
docker run --rm --network none deploywatch-frontend-acceptance npm test
```

The build may need access to the configured image and package registries; the test container itself has networking disabled. This fallback does not verify that the native Windows test command is reliable.

## Codex and submission

The project owner directed Codex in repository inspection, implementation, migrations, security-oriented transport testing, UI development, regression checks and documentation. The owner reviewed results, resolved environment blockers and performed real-data acceptance. See [submission notes and demo script](docs/submission.md) and [screenshot instructions](docs/screenshots/README.md). No license has been selected.

DeployWatch was prepared for the Build with Codex One-Month Challenge. The [sanitized evidence index](docs/evidence/README.md) maps the development lifecycle to available records. The intended final release is **v0.1.0**; its [GitHub release page](https://github.com/66-Raihaan-Shaikh/deploywatch/releases/tag/v0.1.0) remains pending publication or independent verification. The remote tag `v0.1.0` was observed at `af2ab70`; check its target before publishing because a subsequent documentation commit will have a different hash. No public live deployment is claimed.
