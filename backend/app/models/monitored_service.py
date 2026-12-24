from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MonitoredService(Base):
    __tablename__ = "monitored_services"
    __table_args__ = (
        CheckConstraint("environment IN ('production', 'staging', 'development', 'other')", name="ck_service_environment"),
        CheckConstraint("request_timeout_seconds BETWEEN 1 AND 30", name="ck_service_timeout"),
        CheckConstraint("expected_status_code BETWEEN 100 AND 599", name="ck_service_status_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    target_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    environment: Mapped[str] = mapped_column(String(20), nullable=False, server_default="other")
    check_interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    request_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("10"))
    expected_status_code: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("200"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    monitoring_revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
