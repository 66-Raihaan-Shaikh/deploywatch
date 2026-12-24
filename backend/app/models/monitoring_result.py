from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MonitoringResult(Base):
    __tablename__ = "monitoring_results"
    __table_args__ = (
        CheckConstraint("outcome IN ('success', 'failure', 'policy_blocked', 'internal_error')", name="ck_monitoring_outcome"),
        CheckConstraint("trigger_type IN ('manual', 'scheduled')", name="ck_monitoring_trigger"),
        CheckConstraint("http_status_code IS NULL OR http_status_code BETWEEN 100 AND 599", name="ck_monitoring_http_status"),
        CheckConstraint("response_time_ms IS NULL OR response_time_ms >= 0", name="ck_monitoring_duration"),
        Index("ix_monitoring_service_time", "service_id", "checked_at", "id"),
        Index("ix_monitoring_checked_at", "checked_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("monitored_services.id", ondelete="CASCADE"), nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    http_status_code: Mapped[int | None] = mapped_column(Integer)
    response_time_ms: Mapped[float | None] = mapped_column(Float)
    error_category: Mapped[str | None] = mapped_column(String(32))
    error_description: Mapped[str | None] = mapped_column(String(160))
    trigger_type: Mapped[str] = mapped_column(String(16), nullable=False, default="manual")
    config_revision: Mapped[int] = mapped_column(Integer, nullable=False)
