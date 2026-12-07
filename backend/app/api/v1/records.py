"""GET /api/records —— 分页查询历史记录。"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.response import ApiResponse, Err
from app.schemas.analysis import RecordSummary
from app.services import analysis_service

router = APIRouter()


def _parse_time(value: Optional[str], field: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise Err.bad_request(f"invalid {field}, expect ISO8601")


@router.get("/records")
def get_records(
    device_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    has_blood: Optional[bool] = Query(None),
    start_time: Optional[str] = Query(None, description="ISO8601，含"),
    end_time: Optional[str] = Query(None, description="ISO8601，不含"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    start = _parse_time(start_time, "start_time")
    end = _parse_time(end_time, "end_time")
    if start and end and start >= end:
        raise Err.bad_request("start_time must be earlier than end_time")

    items, total = analysis_service.list_records(
        db,
        device_id=device_id,
        status=status,
        has_blood=has_blood,
        start_time=start,
        end_time=end,
        page=page,
        page_size=page_size,
    )
    return ApiResponse.ok(
        {
            "items": [
                RecordSummary.model_validate(i).model_dump(mode="json") for i in items
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )
