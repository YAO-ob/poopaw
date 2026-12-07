"""GET /api/analysis/{id} —— 查询单次分析结果。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.response import ApiResponse, Err
from app.schemas.analysis import AnalysisDetail
from app.services import analysis_service

router = APIRouter()


@router.get("/analysis/{analysis_id}")
def get_analysis(analysis_id: str, db: Session = Depends(get_db)):
    record = analysis_service.get_analysis_detail(db, analysis_id)
    if not record:
        raise Err.not_found(f"analysis not found: {analysis_id}")
    return ApiResponse.ok(AnalysisDetail.model_validate(record).model_dump(mode="json"))
