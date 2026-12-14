"""猫咪档案接口：增删改查 + 头像上传 + 按设备查询。对齐 API.md 第 8 节。"""
from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.response import ApiResponse, Err
from app.schemas.cat import CatCreate, CatOut, CatUpdate
from app.services import cat_service

router = APIRouter()

_ALLOWED_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def _serialize(profile) -> dict:
    return CatOut.model_validate(profile).model_dump(mode="json")


@router.post("/cats")
def create_cat(body: CatCreate, db: Session = Depends(get_db)):
    profile = cat_service.create(
        db,
        cat_name=body.cat_name,
        device_id=body.device_id,
        age_months=body.age_months,
        gender=body.gender,
        breed=body.breed,
        baseline_color=body.baseline_color,
        baseline_shape=body.baseline_shape,
        baseline_weight_g=body.baseline_weight_g,
        notes=body.notes,
        avatar_url=body.avatar_url,
    )
    return ApiResponse.ok(_serialize(profile))


@router.get("/cats")
def list_cats(
    device_id: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    rows = cat_service.list_cats(db, device_id=device_id)
    return ApiResponse.ok([_serialize(r) for r in rows])


# 注意：/cats/avatar 与 /cats/by-device/{device_id} 必须定义在 /cats/{cat_id} 之前，
# 否则 avatar / by-device 会被当成 cat_id 路径参数。
@router.post("/cats/avatar")
async def upload_cat_avatar(file: UploadFile = File(..., description="猫咪头像")):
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

    sub_dir = settings.upload_dir_path / "cats"
    sub_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4()}{ext}"
    (sub_dir / filename).write_bytes(contents)
    avatar_url = f"/uploads/cats/{filename}"
    return ApiResponse.ok({"avatar_url": avatar_url})


@router.get("/cats/by-device/{device_id}")
def get_cat_by_device(device_id: str, db: Session = Depends(get_db)):
    profile = cat_service.get_by_device(db, device_id)
    # 无档案返回 data: null，HTTP 仍 200（不是错误）
    return ApiResponse.ok(_serialize(profile) if profile else None)


@router.get("/cats/{cat_id}")
def get_cat(cat_id: str, db: Session = Depends(get_db)):
    profile = cat_service.get(db, cat_id)
    if not profile:
        raise Err.not_found(f"cat not found: {cat_id}")
    return ApiResponse.ok(_serialize(profile))


@router.put("/cats/{cat_id}")
def update_cat(cat_id: str, body: CatUpdate, db: Session = Depends(get_db)):
    profile = cat_service.update(db, cat_id, body.model_dump(exclude_none=True))
    if not profile:
        raise Err.not_found(f"cat not found: {cat_id}")
    return ApiResponse.ok(_serialize(profile))


@router.delete("/cats/{cat_id}")
def delete_cat(cat_id: str, db: Session = Depends(get_db)):
    if not cat_service.delete(db, cat_id):
        raise Err.not_found(f"cat not found: {cat_id}")
    return ApiResponse.ok({"cat_id": cat_id, "deleted": True})
