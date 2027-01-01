# DeployWatch — submission brief

## Short description

A local operations workspace that brings HTTP service checks, sampled monitoring history, basic incidents and manually recorded deployments together.

## Detailed description

DeployWatch helps developers and operations teams configure HTTP/HTTPS services, inspect real observations and understand what happened over time. Its dashboard shows last-known service states, sampled response times, incident alerts, recoveries and recent deployment records. Service details retain configuration, check history and visualizations; Settings exposes operator-controlled monitoring state.

The interactive MVP runs locally. A separate [public read-only Render demo](https://deploywatch-demo-qr8e.onrender.com) presents synthetic records with monitoring and scheduling disabled. It does not perform deployments, infer deployment causation, provide authentication or claim continuous availability.

## Problem and solution

Service health, failure history and release context are often scattered across tools. DeployWatch combines them in a single workspace with explicit unknown, paused and stale states. Checks are opt-in and use an operator-approved exact-host allowlist.

## Key features

- Service CRUD, environment filters, pause/resume and bounded pagination.
- Manual and optional scheduled HTTP checks; monitoring history, sampled availability and response-time charts.
- Automatic basic incidents for eligible failures and recovery, plus in-app incident visibility.
- Manual deployment records and service-specific release context.
- Read-only operational settings and database-aware health endpoints.

## Technical implementation

React, TypeScript, Vite and Recharts communicate through an Nginx same-origin proxy with a FastAPI backend. SQLAlchemy and Alembic manage PostgreSQL persistence. An asynchronous, single-process scheduler shares a bounded monitoring executor with manual checks. The HTTPX/httpcore transport validates DNS/IP destinations, connects to a validated numeric address, retains original-host TLS verification, and disables redirects and environment proxies. Docker Compose provides the local stack.

## What was built with Codex

The owner directed Codex to inspect the repository, implement the backend and frontend, construct migrations and tests, review secure outbound transport behavior, diagnose local tooling issues and prepare documentation. The owner reviewed the work, resolved Docker environment blockers and personally exercised the application with real monitoring data.

## Challenges and solutions

- **SSRF and DNS rebinding:** validate resolved addresses and pin connections, while preserving the original TLS hostname. Network-level egress controls remain unverified.
- **Misleading monitoring data:** retain unknown and stale states; treat uptime as sampled observations and exclude blocked/internal outcomes from target downtime.
- **Windows test worker startup:** intermittent Vitest startup timeouts remain unresolved; a network-isolated Linux test-container workflow is documented.
- **Incident correctness:** apply transitions with the persisted check, ignore obsolete revisions and prevent duplicate open incidents.

## Testing evidence

Task 08 reported 99 passing backend tests and 33 passing frontend tests in a network-isolated Linux container, successful TypeScript/production build and Compose validation, PostgreSQL migration `20261231_0005`, and three healthy containers. An isolated local API lifecycle verified service changes and deployment persistence, then removed its temporary records.

The owner reported manual acceptance of the dashboard, service details, charts, deployments and settings. A real Example Website session produced 11 checks: 9 successes, 2 failures, 81.8% observed uptime and 357.1 ms average response time for the selected historical window. Values may change with time-window selection or additional checks.

Incident and scheduler behavior have automated test coverage. A live scheduled-monitoring end-to-end acceptance was not performed in the final integrated session. The UI is not a comprehensive accessibility certification.

## Known limitations

- Interactive MVP intended for local use; public demo is read-only with synthetic data. Neither is a production deployment, and network-level egress enforcement is not verified.
- One backend worker and one replica; monitoring and scheduling default to disabled.
- Observed uptime is sampled, not continuous; old observations may be stale and retention affects history.
- Deployments are manual records; no CI/CD, rollback, external notifications or incident collaboration.
- Deployment service selector shows the first 100 services.
- Native Windows Vitest worker startup can intermittently time out; the underlying cause is unconfirmed.

## Two-to-three-minute demonstration script

**0:00–0:20 — Problem.** Introduce DeployWatch as a local workspace for service health, incidents and release context. Explain that monitoring is opt-in.

**0:20–0:50 — Overview and services.** Show real service counts, stale labels and sampled uptime. Open Services and explain registration, expected status, interval and pause/resume. Do not start an external check during the demo without approval.

**0:50–1:25 — Monitoring details.** Open Example Website. Select a window containing the existing observations; show response time, availability and history. Explain that the user's 11-check result is historical and that 81.8% describes observed checks, not continuous uptime.

**1:25–1:50 — Incidents.** Open Incidents and explain that an eligible failed check creates an incident and a later eligible success resolves it. If the list is empty, say so; do not claim a live incident was demonstrated.

**1:50–2:15 — Deployments.** Show the owner's recorded deployment and its service details/Overview context. State that it is a manual record, not a release execution or proof of causation.

**2:15–2:40 — Settings and engineering.** Show disabled monitoring and scheduler, the operator-controlled allowlist, local-only API, and mention Codex-assisted implementation and test results. Close with the local-MVP and security limitations.

## Final submission checklist

- [ ] Confirm the official submission portal, deadline/time zone, eligibility and required fields.
- [ ] Confirm whether a public repository, hosted demo, video, evidence bundle or license is required; no license has been selected.
- [ ] Capture the screenshots listed in [screenshots/README.md](screenshots/README.md) without sensitive data.
- [ ] Record and review the demonstration; use historical results honestly.
- [ ] Review and commit documentation changes, then push the intended branch.
- [ ] Submit the repository, video and any required evidence through the official channel; confirm receipt.

Competition-specific rules and required artifacts have not been established from the repository. Check the organizer's actual submission instructions before treating this list as complete.
