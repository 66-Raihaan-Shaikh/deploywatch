"""Add manual monitoring results and service configuration revision."""
from alembic import op
import sqlalchemy as sa

revision = "20261224_0003"
down_revision = "20261224_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("monitored_services", sa.Column("monitoring_revision", sa.Integer(), nullable=False, server_default="1"))
    op.create_table(
        "monitoring_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("monitored_services.id", ondelete="CASCADE"), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("http_status_code", sa.Integer()),
        sa.Column("response_time_ms", sa.Float()),
        sa.Column("error_category", sa.String(32)),
        sa.Column("error_description", sa.String(160)),
        sa.Column("trigger_type", sa.String(16), nullable=False),
        sa.Column("config_revision", sa.Integer(), nullable=False),
        sa.CheckConstraint("outcome IN ('success', 'failure', 'policy_blocked', 'internal_error')", name="ck_monitoring_outcome"),
        sa.CheckConstraint("trigger_type = 'manual'", name="ck_monitoring_trigger"),
        sa.CheckConstraint("http_status_code IS NULL OR http_status_code BETWEEN 100 AND 599", name="ck_monitoring_http_status"),
        sa.CheckConstraint("response_time_ms IS NULL OR response_time_ms >= 0", name="ck_monitoring_duration"),
    )
    op.create_index("ix_monitoring_service_time", "monitoring_results", ["service_id", "checked_at", "id"])
    op.create_index("ix_monitoring_checked_at", "monitoring_results", ["checked_at"])


def downgrade() -> None:
    op.drop_index("ix_monitoring_checked_at", table_name="monitoring_results")
    op.drop_index("ix_monitoring_service_time", table_name="monitoring_results")
    op.drop_table("monitoring_results")
    op.drop_column("monitored_services", "monitoring_revision")
