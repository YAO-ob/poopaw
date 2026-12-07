"""POST /api/upload —— 硬件端上传图片并触发异步分析。"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.response import ApiResponse, Err
from app.services import analysis_service

router = APIRouter()

_ALLOWED_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


@router.post("/upload")
async def upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="猫砂盆图片"),
    device_id: str = Form(..., description="设备编号"),
    timestamp: int = Form(..., description="采集时间，Unix 毫秒"),
    weight_g: float | None = Form(None, description="称重（克）"),
    db: Session = Depends(get_db),
):
    settings = get_settings()

    # ---- 校验图片类型 ----
    ext = _ALLOWED_TYPES.get(file.content_type or "")
    if not ext:
        raise Err.bad_request(
            f"unsupported image type: {file.content_type}; allowed: {list(_ALLOWED_TYPES)}"
        )

    # ---- 读取并限制大小 ----
    contents = await file.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(contents) == 0:
        raise Err.bad_request("empty file")
    if len(contents) > max_bytes:
        raise Err.bad_request(f"file too large, max {settings.MAX_UPLOAD_MB}MB")

    # ---- 落盘 ----
    filename = f"{uuid.uuid4()}{ext}"
    save_path = settings.upload_dir_path / filename
    try:
        save_path.write_bytes(contents)
    except OSError as e:
        raise Err.internal(f"failed to store image: {e}")

    # ---- 入库（pending）+ 后台触发分析 ----
    analysis_id, status = analysis_service.create_analysis(
        db,
        device_id=device_id,
        timestamp_ms=timestamp,
        weight_g=weight_g,
        image_path=str(save_path),
    )
    background_tasks.add_task(
        analysis_service.run_analysis_background, SessionLocal, analysis_id
    )

    return ApiResponse.ok(
        {"analysis_id": analysis_id, "status": status, "device_id": device_id}
    )
