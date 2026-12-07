"""通用 schema：ORM 基类、分页、带时区 ISO 时间类型。"""
from datetime import datetime
from typing import Annotated, Any, Generic, List, TypeVar

from pydantic import BaseModel, ConfigDict, PlainSerializer

from app.core.timezone import as_shanghai


def _to_iso(dt: datetime) -> str:
    """统一输出带时区的 ISO8601（东八区）。DB 取出的无时区时间按 UTC 处理。"""
    return as_shanghai(dt).isoformat()


# 所有对外时间字段统一使用此类型，保证 API.md 的 ISO8601 约定
IsoDateTime = Annotated[datetime, PlainSerializer(_to_iso, return_type=str)]


class ORMModel(BaseModel):
    """可从 ORM 对象直接构造的 schema 基类。"""
    model_config = ConfigDict(from_attributes=True)


T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int


__all__ = ["ORMModel", "PaginatedResponse", "IsoDateTime"]
