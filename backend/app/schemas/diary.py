"""养猫日记相关 schema。"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class _TrimStr:
    @field_validator("device_id", "mood", check_fields=False)
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        return v.strip() if isinstance(v, str) and v.strip() else (v if v is None else None)


class DiaryCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000, description="日记正文")
    diary_date: Optional[date] = Field(None, description="日记日期，默认今天")
    device_id: Optional[str] = Field(None, description="关联设备编号，可空")
    mood: Optional[str] = Field(None, max_length=32, description="心情/状态标签")
    health_score: Optional[int] = Field(None, ge=0, le=100, description="手动健康评分 0-100")
    note: Optional[str] = Field(None, max_length=2000, description="备注")
    image_url: Optional[str] = Field(None, max_length=512, description="照片相对 URL")

    @field_validator("device_id", "mood")
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class DiaryUpdate(BaseModel):
    content: Optional[str] = Field(None, min_length=1, max_length=5000)
    diary_date: Optional[date] = None
    device_id: Optional[str] = None
    mood: Optional[str] = Field(None, max_length=32)
    health_score: Optional[int] = Field(None, ge=0, le=100)
    note: Optional[str] = Field(None, max_length=2000)
    image_url: Optional[str] = Field(None, max_length=512)

    @field_validator("device_id", "mood")
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None


class DiaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: Optional[str]
    diary_date: date
    mood: Optional[str]
    content: str
    health_score: Optional[int]
    note: Optional[str]
    image_url: Optional[str]
    created_at: datetime
    updated_at: datetime
