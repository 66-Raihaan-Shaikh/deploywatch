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

The unconnected HTTP probe in `app/monitoring/transport.py` validates the target on every call, resolves and validates all returned destination addresses, then sends an HTTPX request whose URL contains the selected numeric IP. HTTPX 0.28.1 and pinned httpcore 1.0.9 use that numeric origin for the TCP connection. The original hostname is used for the Host header and httpcore's `sni_hostname` request extension; httpcore passes it to the TLS backend as the certificate-verification hostname and SNI. Each call creates and closes its own client; redirects, environment proxies, and response-body consumption are disabled. This prevents a second DNS resolution of the original name from changing the destination between validation and connection.

Tests exercise real loopback HTTP and HTTPS sockets with test-only loopback policy injection and ephemeral certificates: original Host and SNI, DNS changes, trusted, mismatched and untrusted certificates, redirects, proxies, cleanup, header limits, and stalled TLS and response headers. Production address validation remains strict. A Linux test found that cancellation during a TLS handshake can leave the underlying httpcore socket open. A small network-stream wrapper delegates TLS to httpcore but closes its underlying socket on handshake cancellation, with shielded cleanup bounded to one second. It is installed through HTTPX/httpcore's private pool-backend attribute and fails closed if the expected pool shape is absent; the HTTPX and httpcore versions are pinned and the integration must be revalidated on upgrades.

The total timeout (at most 30 seconds) covers DNS, connection, TLS and response headers; each HTTPX operation also has the configured timeout. DNS acquisition and lookup each have a default three-second bound within the total deadline. Cancellation cannot stop an already-running system resolver thread, so its DNS slot remains occupied until completion. Slots are per probe instance, not a global outbound concurrency limit; a later scheduler must share one instance and impose its own bounded concurrency. Synchronous TLS context creation and operating-system scheduling are not hard real-time bounded; if socket close itself does not complete within the cleanup bound, closure is not guaranteed. The pinned HTTP/1.1 parser rejects oversized incomplete headers; no response body is intentionally read, although the networking stack can buffer data arriving with headers.

The probe is ready for the Task 04B integration work, but is not enabled by this milestone. Application-level destination checks are not network isolation: Docker's default bridge has no verified egress restriction. A deployment must separately enforce IPv4 and IPv6 egress rules, including metadata, private networks and translation paths. Review address classification and the httpcore SNI mechanism and rerun these tests when dependencies, DNS configuration, routing, or supported Python versions change.

## Frontend and deployment

React and TypeScript provide a responsive, accessible dark application shell. It probes the real readiness endpoint and represents only its connection state. Development uses Vite's API proxy; Docker uses Nginx to proxy `/api` to the backend. Compose starts PostgreSQL first, then the API, then the frontend, based on health checks.

The frontend health check requests Nginx over IPv4 loopback: `localhost` can resolve to IPv6 while the configured Nginx listener is IPv4. Published development ports bind only to host loopback. Docker build contexts exclude local dependencies, generated output, caches, and environment files.
