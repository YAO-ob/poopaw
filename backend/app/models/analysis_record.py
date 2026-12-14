"""分析记录表：一次图片上传对应一条记录。"""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class AnalysisRecord(Base, TimestampMixin):
    __tablename__ = "analysis_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    analysis_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    device_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("devices.device_id"), index=True, nullable=False
    )

    # ---- 上传元数据 ----
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    weight_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    image_path: Mapped[str] = mapped_column(String(512), nullable=False)

    # ---- 分析状态 ----
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ---- 分析结果（完成前为 NULL）----
    health_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    has_blood: Mapped[Optional[bool]] = mapped_column(nullable=True)
    has_mucus: Mapped[Optional[bool]] = mapped_column(nullable=True)
    color: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    shape: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    frequency: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    advice: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    raw_features: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    foreign_objects: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
