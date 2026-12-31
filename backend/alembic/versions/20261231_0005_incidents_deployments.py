"""Add incidents and manually recorded deployments."""
from alembic import op
import sqlalchemy as sa

revision = "20261231_0005"
down_revision = "20261224_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("incidents", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("monitored_services.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)), sa.Column("failure_reason", sa.String(160)),
        sa.Column("config_revision", sa.Integer(), nullable=False))
    op.create_index("ix_incident_open_service", "incidents", ["service_id"], unique=True,
                    postgresql_where=sa.text("resolved_at IS NULL"), sqlite_where=sa.text("resolved_at IS NULL"))
    op.create_table("deployments", sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("monitored_services.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.String(200), nullable=False), sa.Column("environment", sa.String(20), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False), sa.Column("notes", sa.String(1000)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("environment IN ('production', 'staging', 'development', 'other')", name="ck_deployment_environment"),
        sa.CheckConstraint("outcome IN ('success', 'failure', 'in_progress')", name="ck_deployment_outcome"))
    op.create_index("ix_deployment_created", "deployments", ["created_at", "id"])


def downgrade() -> None:
    op.drop_table("deployments")
    op.drop_table("incidents")
