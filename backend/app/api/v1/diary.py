"""养猫日记接口：增删改查 + 照片上传。"""
from __future__ import annotations

import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.response import ApiResponse, Err
from app.schemas.diary import DiaryCreate, DiaryOut, DiaryUpdate
from app.services import diary_service

router = APIRouter()

_ALLOWED_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


@router.post("/diary")
def create_diary(body: DiaryCreate, db: Session = Depends(get_db)):
    diary = diary_service.create(
        db,
        content=body.content,
        diary_date=body.diary_date,
        device_id=body.device_id,
        mood=body.mood,
        health_score=body.health_score,
        note=body.note,
        image_url=body.image_url,
    )
    return ApiResponse.ok(DiaryOut.model_validate(diary).model_dump(mode="json"))


@router.get("/diary")
def list_diary(
    device_id: Optional[str] = Query(None),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    rows, total = diary_service.list_diaries(
        db,
        device_id=device_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )
    data = {
        "items": [DiaryOut.model_validate(r).model_dump(mode="json") for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
    return ApiResponse.ok(data)


@router.get("/diary/{diary_id}")
def get_diary(diary_id: int, db: Session = Depends(get_db)):
    diary = diary_service.get(db, diary_id)
    if not diary:
        raise Err.not_found(f"diary not found: {diary_id}")
    return ApiResponse.ok(DiaryOut.model_validate(diary).model_dump(mode="json"))


@router.put("/diary/{diary_id}")
def update_diary(diary_id: int, body: DiaryUpdate, db: Session = Depends(get_db)):
    diary = diary_service.update(db, diary_id, body.model_dump(exclude_none=True))
    if not diary:
        raise Err.not_found(f"diary not found: {diary_id}")
    return ApiResponse.ok(DiaryOut.model_validate(diary).model_dump(mode="json"))


@router.delete("/diary/{diary_id}")
def delete_diary(diary_id: int, db: Session = Depends(get_db)):
    if not diary_service.delete(db, diary_id):
        raise Err.not_found(f"diary not found: {diary_id}")
    return ApiResponse.ok({"id": diary_id, "deleted": True})


@router.post("/diary/upload")
async def upload_diary_image(file: UploadFile = File(..., description="日记照片")):
    settings = get_settings()
    ext = _ALLOWED_TYPES.get(file.content_type or "")
    if not ext:
        raise Err.bad_request(
            f"unsupported image type: {file.content_type}; allowed: {list(_ALLOWED_TYPES)}"
        )
    contents = await file.read()
    if len(contents) == 0:
        raise Err.bad_request("empty file")
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(contents) > max_bytes:
        raise Err.bad_request(f"file too large, max {settings.MAX_UPLOAD_MB}MB")

    sub_dir = settings.upload_dir_path / "diary"
    sub_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4()}{ext}"
    (sub_dir / filename).write_bytes(contents)
    image_url = f"/uploads/diary/{filename}"
    return ApiResponse.ok({"image_url": image_url})
