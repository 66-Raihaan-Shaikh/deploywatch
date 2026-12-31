# DeployWatch v0.1.0 — Initial MVP Release

**Intended tag:** `v0.1.0`

DeployWatch is a local-development MVP for HTTP service monitoring, incident visibility and manually recorded deployment history.

## What's included

- Service configuration, pause/resume and a responsive operations workspace.
- Opt-in manual and scheduled checks, persisted history, sampled availability and response-time charts.
- Basic automatic incident opening and recovery, plus in-app visibility.
- Manual deployment records, service-specific context and operational settings.
- PostgreSQL persistence, Alembic migrations and Docker Compose startup.

## Getting started

Follow the [README setup instructions](../../README.md#configuration) to configure local credentials and start the stack with Docker Compose. Open `http://localhost:5173`; API documentation is at `http://localhost:8000/docs`. Outbound monitoring and scheduling are disabled by default.

## Verification

The Task 08 report recorded 99 passing backend tests, 33 passing frontend tests in network-isolated Linux, a successful TypeScript/production build and Compose configuration validation, migration `20261231_0005`, and three healthy local containers. The owner separately reported manual application acceptance. These are historical results; live scheduled-monitoring end-to-end acceptance remains incomplete.

## Known limitations

The API is unauthenticated and intended for loopback-only development. The supported deployment uses one backend worker and one replica; network-level egress enforcement has not been verified. Uptime is sampled, not continuous. Deployment entries do not execute releases or establish incident causation. Native Windows Vitest startup can intermittently time out; a Linux fallback is documented. Authentication, external notifications, CI/CD integration and rollback are not included.

## Documentation and competition context

See the [README](../../README.md), [architecture decisions](../architecture.md), [submission brief](../submission.md) and [Codex evidence index](README.md). The project was prepared for the Build with Codex One-Month Challenge. It is an MVP, not a production-ready service.

The remote `v0.1.0` tag was observed at `af2ab70`; the GitHub release page has not been independently verified. If a later documentation commit is intended in the release, review the existing tag target before publishing. No tag or release was changed during this audit.
