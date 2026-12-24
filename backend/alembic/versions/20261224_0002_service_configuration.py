"""Add service configuration without rewriting existing records."""
from alembic import op
import sqlalchemy as sa

revision = "20261224_0002"
down_revision = "20261224_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("monitored_services", sa.Column("description", sa.String(500), nullable=True))
    op.add_column("monitored_services", sa.Column("environment", sa.String(20), nullable=False, server_default="other"))
    op.add_column("monitored_services", sa.Column("request_timeout_seconds", sa.Integer(), nullable=False, server_default="10"))
    op.add_column("monitored_services", sa.Column("expected_status_code", sa.Integer(), nullable=False, server_default="200"))
    op.create_check_constraint("ck_service_environment", "monitored_services", "environment IN ('production', 'staging', 'development', 'other')")
    op.create_check_constraint("ck_service_timeout", "monitored_services", "request_timeout_seconds BETWEEN 1 AND 30")
    op.create_check_constraint("ck_service_status_code", "monitored_services", "expected_status_code BETWEEN 100 AND 599")


def downgrade() -> None:
    op.drop_constraint("ck_service_status_code", "monitored_services", type_="check")
    op.drop_constraint("ck_service_timeout", "monitored_services", type_="check")
    op.drop_constraint("ck_service_environment", "monitored_services", type_="check")
    op.drop_column("monitored_services", "expected_status_code")
    op.drop_column("monitored_services", "request_timeout_seconds")
    op.drop_column("monitored_services", "environment")
    op.drop_column("monitored_services", "description")
