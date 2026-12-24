# Architecture decisions

## Day 1 boundary

This release establishes deployable platform foundations. It deliberately excludes scheduled HTTP checks, event history, incidents, notifications, authentication, authorization, and analytics. The interface avoids invented service counts, uptime percentages, or response-time charts.

## Backend

FastAPI exposes versioned HTTP routes under `/api/v1`. The application factory accepts a database URL so tests can start the same application with isolated infrastructure. The readiness route makes a lightweight `SELECT 1` connection check and returns a generic `503` response on a SQLAlchemy failure. It never returns exception text or connection information.

SQLAlchemy 2.x declarative mapping defines `MonitoredService`; Alembic owns all production schema changes. The API does not create tables at startup, making schema evolution explicit and predictable.

## Data model

`monitored_services` holds the durable configuration for future checks: an identifier, service name, HTTP/HTTPS target URL, intended check interval, active flag, and audit timestamps.

## Frontend and deployment

React and TypeScript provide a responsive, accessible dark application shell. It probes the real readiness endpoint and represents only its connection state. Development uses Vite's API proxy; Docker uses Nginx to proxy `/api` to the backend. Compose starts PostgreSQL first, then the API, then the frontend, based on health checks.

The frontend health check requests Nginx over IPv4 loopback: `localhost` can resolve to IPv6 while the configured Nginx listener is IPv4. Published development ports bind only to host loopback. Docker build contexts exclude local dependencies, generated output, caches, and environment files.
