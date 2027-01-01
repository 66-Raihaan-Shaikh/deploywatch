# Read-only cloud demonstration

The demo is a separate Docker image, database and configuration from the interactive local Compose application. It serves the React build and FastAPI on one origin. All displayed service, check, incident and deployment records are synthetic. The API rejects methods other than GET and HEAD; the UI disables mutation controls. Demo startup rejects enabled monitoring, scheduling or a nonempty hostname allowlist. No live checks are performed.

This is a public, read-only demonstration, not an authenticated production deployment. Request concurrency, query-string and declared body sizes, and the SQLAlchemy connection pool are bounded per process. There is no distributed rate limiting or verified network-level egress restriction. Run exactly one worker and one instance.

## Render setup after approval

No cloud resources are created by this repository automatically. Confirm your Render account eligibility, plan, spend limits and charges first. Render's free web service may sleep after inactivity and its free PostgreSQL database expires; check current provider terms.

1. Push a reviewed commit that contains `render.yaml` and `Dockerfile.demo`. Do not alter existing tags.
2. In the Render dashboard choose **New > Blueprint**, connect the GitHub repository and select that reviewed branch or commit. Inspect the proposed resources before confirming creation: one Docker web service and one new PostgreSQL 16 database in the same region. Confirm the free plan is available and acceptable.
3. The Blueprint supplies the database's internal connection string as `DATABASE_URL`, sets `DEMO_MODE=true`, `DEMO_SEED=true`, `MONITORING_ENABLED=false`, `MONITORING_SCHEDULER_ENABLED=false`, and an empty `MONITORING_ALLOWED_HOSTS`. Render supplies `PORT`. Never paste credentials into source files, logs or screenshots.
4. Confirm the database Networking / Access Control configuration has no external IP allowlist entries. The Blueprint declares `ipAllowList: []`, but verify the actual dashboard state and test that external connections are blocked. Keep the database internal URL.
5. Deploy and wait for `/api/v1/health/ready`. Startup refuses an existing unmarked database before migrations, applies Alembic, then transactionally inserts a marker and synthetic data. Repeat startup does not duplicate records. If initialization is interrupted after migration but before the marker is committed, startup refuses the unmarked schema; investigate and use a separately approved fresh demo database rather than deleting or altering existing data.
6. Open the provider's HTTPS URL. Verify the persistent synthetic-data notice, all pages, direct service-detail refresh, charts, health/readiness, blocked POST/PATCH/DELETE, disabled monitoring and scheduling, and no direct backend or external database bypass. Confirm persistence after a restart and account for free-tier cold starts.

The demo-specific image requires `DEMO_MODE=true`, `DEMO_SEED=true`, and an explicit PostgreSQL `DATABASE_URL`; it exits otherwise. It uses a demo-only marker table outside the application migration chain to identify the dedicated seeded database. It is not a general-purpose initializer for user data. Never point it at the interactive local database.

For rollback, redeploy a previously reviewed compatible image or commit. Image rollback does not reverse schema changes: review migration compatibility and backups separately, and never automatically downgrade or remove a volume.

The owner reports that the public read-only demo is deployed at [deploywatch-demo-qr8e.onrender.com](https://deploywatch-demo-qr8e.onrender.com). A later evidence update observed the public readiness response; platform firewall settings, write rejections, restart persistence and cold-start behavior were not independently retested in that update. The owner reports the database dashboard displayed an expiry of 31 January 2027; confirm its current status with the provider.
