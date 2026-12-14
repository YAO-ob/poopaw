"""养猫日记业务逻辑：增删改查。"""
from __future__ import annotations

from datetime import date
from typing import List, Optional, Tuple

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.timezone import now_shanghai
from app.models.cat_diary import CatDiary


def create(
    db: Session,
    content: str,
    diary_date: Optional[date] = None,
    device_id: Optional[str] = None,
    mood: Optional[str] = None,
    health_score: Optional[int] = None,
    note: Optional[str] = None,
    image_url: Optional[str] = None,
) -> CatDiary:
    diary = CatDiary(
        device_id=device_id,
        diary_date=diary_date or now_shanghai().date(),
        mood=mood,
        content=content,
        health_score=health_score,
        note=note,
        image_url=image_url,
    )
    db.add(diary)
    db.commit()
    db.refresh(diary)
    return diary


def get(db: Session, diary_id: int) -> Optional[CatDiary]:
    return db.get(CatDiary, diary_id)


def list_diaries(
    db: Session,
    device_id: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    page: int = 1,
    page_size: int = 20,
) -> Tuple[List[CatDiary], int]:
    q = db.query(CatDiary)
    if device_id:
        q = q.filter(CatDiary.device_id == device_id)
    if start_date:
        q = q.filter(CatDiary.diary_date >= start_date)
    if end_date:
        q = q.filter(CatDiary.diary_date <= end_date)
    total = q.count()
    rows = (
        q.order_by(desc(CatDiary.diary_date), desc(CatDiary.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return rows, total


def update(db: Session, diary_id: int, data: dict) -> Optional[CatDiary]:
    diary = get(db, diary_id)
    if not diary:
        return None
    for key, value in data.items():
        if value is not None and hasattr(diary, key):
            setattr(diary, key, value)
    db.commit()
    db.refresh(diary)
    return diary


def delete(db: Session, diary_id: int) -> bool:
    diary = get(db, diary_id)
    if not diary:
        return False
    db.delete(diary)
    db.commit()
    return True
