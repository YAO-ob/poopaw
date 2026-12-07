"""告警表：分析触发的异常告警。"""
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Alert(Base, TimestampMixin):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    analysis_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("analysis_records.analysis_id"), index=True, nullable=True
    )
    device_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)

    type: Mapped[str] = mapped_column(String(32), nullable=False)  # blood / mucus / abnormal_color / low_score ...
    level: Mapped[str] = mapped_column(String(16), nullable=False)  # info / warning / critical
    message: Mapped[str] = mapped_column(Text, nullable=False)

    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
