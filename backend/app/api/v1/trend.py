"""GET /api/trend —— 健康趋势数据。"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.response import ApiResponse, Err
from app.services import analysis_service

router = APIRouter()


@router.get("/trend")
def get_trend(
    device_id: str = Query(..., description="设备编号"),
    days: int = Query(7, ge=1, le=30, description="统计天数"),
    db: Session = Depends(get_db),
):
    if not device_id.strip():
        raise Err.bad_request("device_id is required")
    data = analysis_service.get_trend(db, device_id=device_id, days=days)
    return ApiResponse.ok(data)
