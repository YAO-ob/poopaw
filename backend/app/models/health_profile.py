"""健康档案表：每只猫的基线信息（用于趋势对比与建议生成）。"""
from typing import Optional

from sqlalchemy import Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class HealthProfile(Base, TimestampMixin):
    __tablename__ = "health_profiles"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    cat_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    cat_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    device_id: Mapped[Optional[str]] = mapped_column(String(64), index=True, nullable=True)

    age_months: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    gender: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    breed: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # 基线（正常参考值）
    baseline_color: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    baseline_shape: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    baseline_weight_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    avatar_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
