"""猫咪档案业务逻辑：增删改查 + 按设备查询。"""
from __future__ import annotations

import uuid
from typing import List, Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.health_profile import HealthProfile


def create(
    db: Session,
    cat_name: str,
    device_id: Optional[str] = None,
    age_months: Optional[int] = None,
    gender: Optional[str] = None,
    breed: Optional[str] = None,
    baseline_color: Optional[str] = None,
    baseline_shape: Optional[str] = None,
    baseline_weight_g: Optional[int] = None,
    notes: Optional[str] = None,
    avatar_url: Optional[str] = None,
) -> HealthProfile:
    profile = HealthProfile(
        cat_id=uuid.uuid4().hex,
        cat_name=cat_name,
        device_id=device_id,
        age_months=age_months,
        gender=gender,
        breed=breed,
        baseline_color=baseline_color,
        baseline_shape=baseline_shape,
        baseline_weight_g=baseline_weight_g,
        notes=notes,
        avatar_url=avatar_url,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def get(db: Session, cat_id: str) -> Optional[HealthProfile]:
    return db.query(HealthProfile).filter(HealthProfile.cat_id == cat_id).first()


def get_by_device(db: Session, device_id: str) -> Optional[HealthProfile]:
    """按设备取一条档案（取最新创建的），无则返回 None。"""
    return (
        db.query(HealthProfile)
        .filter(HealthProfile.device_id == device_id)
        .order_by(desc(HealthProfile.created_at))
        .first()
    )


def list_cats(db: Session, device_id: Optional[str] = None) -> List[HealthProfile]:
    q = db.query(HealthProfile)
    if device_id:
        q = q.filter(HealthProfile.device_id == device_id)
    return q.order_by(desc(HealthProfile.created_at), desc(HealthProfile.id)).all()


def update(db: Session, cat_id: str, data: dict) -> Optional[HealthProfile]:
    profile = get(db, cat_id)
    if not profile:
        return None
    for key, value in data.items():
        if value is not None and hasattr(profile, key):
            setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    return profile


def delete(db: Session, cat_id: str) -> bool:
    profile = get(db, cat_id)
    if not profile:
        return False
    db.delete(profile)
    db.commit()
    return True
