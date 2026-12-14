"""养猫日记表：用户手动记录猫咪日常情况（文字、心情、评分、照片等）。"""
from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import Date, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class CatDiary(Base, TimestampMixin):
    __tablename__ = "cat_diaries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # 可关联到具体设备/猫咪，也可为空（通用日记）
    device_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("devices.device_id"), index=True, nullable=True
    )
    diary_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    mood: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)  # 心情/状态标签
    content: Mapped[str] = mapped_column(Text, nullable=False)  # 日记正文
    health_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # 手动健康评分 0-100
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # 备注
    image_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)  # 照片相对 URL
