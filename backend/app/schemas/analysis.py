"""上传 / 分析详情 / 历史记录 / 趋势 相关 schema。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.common import IsoDateTime, ORMModel, PaginatedResponse


# ---------- 上传 ----------
class UploadResponse(ORMModel):
    analysis_id: str
    status: str
    device_id: str


# ---------- 分析详情 ----------
class AnalysisDetail(ORMModel):
    analysis_id: str
    device_id: str
    status: str
    captured_at: IsoDateTime
    weight_g: Optional[float] = None
    health_score: Optional[int] = None
    has_blood: Optional[bool] = None
    has_mucus: Optional[bool] = None
    color: Optional[str] = None
    shape: Optional[str] = None
    frequency: Optional[float] = None
    advice: Optional[str] = None
    raw_features: Optional[Dict[str, Any]] = None
    foreign_objects: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: IsoDateTime


# ---------- 历史记录（摘要）----------
class RecordSummary(ORMModel):
    analysis_id: str
    device_id: str
    captured_at: IsoDateTime
    status: str
    health_score: Optional[int] = None
    has_blood: Optional[bool] = None
    has_mucus: Optional[bool] = None
    color: Optional[str] = None
    shape: Optional[str] = None
    foreign_objects: Optional[Dict[str, Any]] = None


class RecordListResponse(PaginatedResponse[RecordSummary]):
    pass


# ---------- 趋势 ----------
class TrendPoint(BaseModel):
    date: str  # YYYY-MM-DD
    count: int
    avg_score: Optional[float] = None
    has_blood_count: int
    has_mucus_count: int
    foreign_objects_count: int
    frequency: Optional[float] = None


class TrendSummary(BaseModel):
    avg_score: Optional[float] = None
    abnormal_count: int
    min_score: Optional[int] = None
    trend_direction: str  # up / down / flat


class TrendResponse(BaseModel):
    device_id: str
    days: int
    points: List[TrendPoint]
    summary: TrendSummary
