"""Permit scheduled monitoring results."""
from alembic import op

revision = "20261224_0004"
down_revision = "20261224_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_monitoring_trigger", "monitoring_results", type_="check")
    op.create_check_constraint("ck_monitoring_trigger", "monitoring_results", "trigger_type IN ('manual', 'scheduled')")


def downgrade() -> None:
    # Scheduled rows must be handled explicitly by the operator before downgrade.
    op.drop_constraint("ck_monitoring_trigger", "monitoring_results", type_="check")
    op.create_check_constraint("ck_monitoring_trigger", "monitoring_results", "trigger_type = 'manual'")
