# Architecture decisions

## Day 1 boundary

This release establishes deployable platform foundations. It deliberately excludes scheduled HTTP checks, event history, incidents, notifications, authentication, authorization, and analytics. The interface avoids invented service counts, uptime percentages, or response-time charts.

## Backend

FastAPI exposes versioned HTTP routes under `/api/v1`. The application factory accepts a database URL so tests can start the same application with isolated infrastructure. The readiness route makes a lightweight `SELECT 1` connection check and returns a generic `503` response on a SQLAlchemy failure. It never returns exception text or connection information.

SQLAlchemy 2.x declarative mapping defines `MonitoredService`; Alembic owns all production schema changes. The API does not create tables at startup, making schema evolution explicit and predictable.

## Data model

`monitored_services` holds the durable configuration for future checks: an identifier, service name, HTTP/HTTPS target URL, intended check interval, active flag, and audit timestamps.

The additive service configuration migration adds an optional description, environment, timeout and expected HTTP status with safe defaults for existing rows. The API validates names, ranges and the relationship between timeout and interval; responses report `unknown` monitoring status because no checks exist. Lists are ordered by ID with bounded pagination and environment/active filters. PATCH distinguishes omitted fields from a nullable description. Database exceptions are rolled back and returned as generic failures.

Registration validates URL syntax and rejects local or non-public IP literals without making DNS requests. It cannot establish that a hostname will resolve safely later. Before any outbound monitoring, enforce connection-time DNS and IP validation, DNS rebinding protection, redirect restrictions and outbound network controls. Service endpoints have no authentication and must remain bound to local development access. Legacy service targets should be reviewed before monitoring is introduced.

An unconnected experimental HTTP probe in `app/monitoring/transport.py` resolves and validates all returned addresses, requests a numeric address while retaining the original Host and TLS hostname, disables redirects and environment proxies, and does not consume response bodies. Its unit tests exercise mocked DNS and HTTP transport. The probe is not wired to the application: real-socket destination pinning, TLS hostname verification, DNS timeout behavior, response bounds, and network policy have not yet been verified end to end. It must remain disabled until those controls are independently verified. Docker's default bridge network does not enforce outbound restrictions; a deployment needs separate egress policy that blocks private, metadata, and other prohibited destinations, including IPv6 and translation paths.

## Frontend and deployment

React and TypeScript provide a responsive, accessible dark application shell. It probes the real readiness endpoint and represents only its connection state. Development uses Vite's API proxy; Docker uses Nginx to proxy `/api` to the backend. Compose starts PostgreSQL first, then the API, then the frontend, based on health checks.

The frontend health check requests Nginx over IPv4 loopback: `localhost` can resolve to IPv6 while the configured Nginx listener is IPv4. Published development ports bind only to host loopback. Docker build contexts exclude local dependencies, generated output, caches, and environment files.
