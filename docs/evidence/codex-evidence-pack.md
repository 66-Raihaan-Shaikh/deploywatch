# DeployWatch - Codex Evidence Pack

## Scope and evidence policy

DeployWatch is a local MVP for service monitoring, sampled observations, basic incidents and manually recorded deployments. This pack describes the project-specific record through the Task 09 submission-preparation checkpoint. It distinguishes repository evidence, assistant reports and owner-reported acceptance; a request alone does not prove execution. No private reasoning or system prompts are included.

Two session files were identified by their recorded DeployWatch working directory. The main session started 2026-12-24 05:41:29.036 UTC and the fork started 2026-12-31 10:26:48.277 UTC. Their recorded title is truncated: “You are the lead software engineer responsible for building…”. At the initial discovery snapshot the main session had 31 visible user messages and 171 visible assistant messages (146 commentary, 25 final); the fork had one visible user message and no assistant message. The subsequent professional PDF export included 33 visible user and 176 visible assistant messages across both files. These snapshots are not independently deduplicated totals; the fork may overlap.

## Understand

The initial request identified developers, DevOps and operations teams, HTTP/HTTPS monitoring, PostgreSQL persistence, availability and a local Windows/PowerShell workflow. Task 01 specified FastAPI, React, TypeScript, Docker and tests; it prohibited invented metrics, automatic commits and unapproved deletion. Evidence: initial project conversation, AGENTS.md, README.md and commit cef0f84.

## Plan

Successive tasks specified additive Alembic migrations, service CRUD, opt-in monitoring, connection-time destination validation, bounded concurrency, scheduling, incident semantics and dashboards using stored data. Architecture and safety choices are documented in docs/architecture.md. Where rationale was not recorded, the documents describe the resulting design rather than inventing an original decision.

## Build

The foundation (cef0f84) introduced API, frontend, database and containers; service management followed in d1b7a62. Secure transport hardening is in 9724031; monitoring execution and persistence in 819f88a; scheduling and retention in a68b61a. Frontend management and dashboard work appears in ac7697f and 2bd4ee9. Incidents and manual deployments were added in 705f3a5, with dashboard integration in ed675d4. Deployment records do not execute releases.

## Test

The Task 08 execution report recorded 99 backend tests passing and 33 frontend tests passing in a network-isolated Linux container. It recorded a passing TypeScript/production build and Compose configuration, migration 20261231_0005 at head, healthy Compose containers, and an isolated local service/deployment API lifecycle with cleanup. These are historical results; this evidence task did not rerun suites.

The owner reported manual acceptance of Overview, service details, charts, incidents, deployments, settings and persistence. The owner reported 11 real Example Website checks: 9 successful, 2 failed, 81.8% observed uptime and 357.1 ms average response time in the selected historical window. These are not a live test in this task; sampled uptime is not continuous availability.

Automated tests exercise incident transitions and scheduler behavior. A live scheduled-monitoring end-to-end acceptance was not performed in the final integrated session. Real-socket HTTP/TLS tests are in backend/tests/test_monitoring_real_socket.py. Windows Vitest startup intermittently times out; its cause is unconfirmed. The production build has a large-chunk warning.

## Review

Recorded reviews include Docker health/context fixes (76cc759), DNS/IP and TLS connection-pinning tests (9724031), monitoring outcome semantics, stale observations and frontend interaction review. Task 05C addressed misleading notification styling, in-flight submissions and cooldown presentation. This is not an independent penetration test, full accessibility audit or evidence of a pull-request review.

## Document

README.md provides setup and limitations; AGENTS.md gives engineering and safety constraints; docs/architecture.md describes transport, scheduler, incidents and data; docs/submission.md contains a demo and submission checklist. Commit af2ab70 is the documentation checkpoint.

## Ship

The recorded Git history includes 14 commits through af2ab70; the configured remote points to the project repository. Task 08 reported a local Compose rebuild, migration verification, loopback-only ports and healthy containers. A subsequent read-only remote check found main and tags DeployWatch.v0.1, v0.1 and v0.1.0 at af2ab70. The owner reported two existing GitHub releases; release-page publication and public repository visibility were not independently verified. No public deployment is claimed. Runnable setup is in README.md.

## Automate

Application automation includes the opt-in scheduler, monitoring retention, automatic incident transitions, health checks and Compose startup migrations. The repository includes .github/workflows/ci.yml; its presence is not proof of a completed remote run. Recorded Codex capabilities include repository inspection, code edits, shell commands, tests, documentation and local browser interaction. No scheduled Codex automation or formal pull-request review is claimed.

## Recorded models and reasoning effort

| Model | Effort | Recorded turn contexts |
| --- | --- | --- |
| gpt-5.6-terra | medium | One, 2026-12-24 05:41:29 UTC, at project start. |
| gpt-6.1-terra | medium | 22, between 2026-12-24 06:41:17 UTC and 2026-12-31 09:43:53 UTC. |
| gpt-6.1-terra | high | Five, between 2026-12-31 10:04:19 UTC and 12:46:08 UTC. |

These are recorded contexts, not complete per-message attribution. Selection rationale is not recorded; the periods cover development, verification and documentation, but assigning every task to a specific model would be speculative. The fork has no model or effort metadata.

## Usage metadata

One main-session cumulative snapshot recorded input 235,213,469; cached input 232,078,398; output 324,890; reasoning output 73,479; total 235,538,359 tokens. These are recorded cumulative values at discovery, not a sum of 1,013 cumulative events. Cached input is a subset of input and reasoning output is within output; do not add them again. The active session may grow after the snapshot. The fork has no recorded usage. Per-message usage and complete cross-session billable totals are not established.

## Capabilities and commands

Visible records show file inspection, patching, PowerShell command execution, Git status/history checks, Docker Compose, backend/frontend tests, browser UI inspection and documentation. Examples include pytest backend/tests -q; docker run --rm --network none deploywatch-frontend-acceptance npm test; docker compose config --quiet; git diff --check; and docker compose exec -T backend alembic current. This is not an exhaustive command log.

## Limits and confidentiality

The separately stored transcript export includes visible user and assistant commentary/final messages, with automated redaction; private reasoning, system/developer messages, raw tool outputs and attachments are excluded. Automatic redaction cannot guarantee removal of every private detail: the owner must review before upload. Session storage may be incomplete, compacted or forked. Missing exact per-message model attribution, usage and rationale are not invented.

The API is unauthenticated and local-only; network-level egress enforcement has not been verified. No license was selected. No production readiness is claimed.
