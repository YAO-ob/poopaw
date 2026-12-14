"""猫咪档案相关 schema：字段严格对齐 API.md 第 8 节。"""
from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

Gender = Optional[Literal["male", "female", "unknown"]]

# 可选字符串字段统一 strip，空串归 None（避免存进全空格）
_OPTIONAL_STR_FIELDS = (
    "device_id",
    "breed",
    "baseline_color",
    "baseline_shape",
    "notes",
    "avatar_url",
)


class _OptionalStrStrip(BaseModel):
    """可选字符串字段统一 strip，空串归 None。作为 CatCreate/Update 的基类。"""

    model_config = ConfigDict(extra="ignore")

    @field_validator(*_OPTIONAL_STR_FIELDS, check_fields=False, mode="before")
    @classmethod
    def _strip_optional(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            return v
        v = v.strip()
        return v or None


class CatCreate(_OptionalStrStrip):
    cat_name: str = Field(..., min_length=1, max_length=32, description="猫咪名字，1~32 字")
    device_id: Optional[str] = Field(None, max_length=64, description="关联设备编号，可空")
    age_months: Optional[int] = Field(None, ge=0, description="月龄，≥0")
    gender: Gender = Field(None, description="性别：male/female/unknown")
    breed: Optional[str] = Field(None, max_length=32, description="品种")
    baseline_color: Optional[str] = Field(None, max_length=16, description="基线粪便颜色")
    baseline_shape: Optional[str] = Field(None, max_length=16, description="基线粪便性状")
    baseline_weight_g: Optional[int] = Field(None, ge=0, description="基线单次体重（克），≥0")
    notes: Optional[str] = Field(None, max_length=1000, description="备注")
    avatar_url: Optional[str] = Field(None, max_length=512, description="头像相对 URL")

    @field_validator("cat_name")
    @classmethod
    def _cat_name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("cat_name must not be blank")
        return v


class CatUpdate(_OptionalStrStrip):
    cat_name: Optional[str] = Field(None, min_length=1, max_length=32)
    device_id: Optional[str] = Field(None, max_length=64)
    age_months: Optional[int] = Field(None, ge=0)
    gender: Gender = Field(None)
    breed: Optional[str] = Field(None, max_length=32)
    baseline_color: Optional[str] = Field(None, max_length=16)
    baseline_shape: Optional[str] = Field(None, max_length=16)
    baseline_weight_g: Optional[int] = Field(None, ge=0)
    notes: Optional[str] = Field(None, max_length=1000)
    avatar_url: Optional[str] = Field(None, max_length=512)

    @field_validator("cat_name")
    @classmethod
    def _cat_name_not_blank(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("cat_name must not be blank")
        return v


class CatOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cat_id: str
    cat_name: Optional[str]
    device_id: Optional[str]
    age_months: Optional[int]
    gender: Optional[str]
    breed: Optional[str]
    baseline_color: Optional[str]
    baseline_shape: Optional[str]
    baseline_weight_g: Optional[int]
    notes: Optional[str]
    avatar_url: Optional[str]
    created_at: datetime
    updated_at: datetime
