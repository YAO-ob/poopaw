"""分析 service：创建记录、后台跑分析、详情/列表/趋势查询。"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, func
from sqlalchemy.orm import Session, sessionmaker

from app.core.response import Err
from app.core.timezone import as_shanghai, now_shanghai
from app.models.analysis_record import AnalysisRecord
from app.models.device import Device
from app.services import ai_analyzer
from app.services.alert_service import create_alerts_for_analysis


# ---------- 工具 ----------
def _ts_ms_to_datetime(timestamp_ms: int) -> datetime:
    if timestamp_ms <= 0:
        raise Err.bad_request("timestamp must be positive unix milliseconds")
    try:
        return datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError) as e:
        raise Err.bad_request(f"invalid timestamp: {e}")


def _ensure_device(db: Session, device_id: str) -> Device:
    device = db.query(Device).filter(Device.device_id == device_id).first()
    if not device:
        device = Device(device_id=device_id, is_active=True)
        db.add(device)
        db.flush()
    return device


def _frequency_for(db: Session, device_id: str, captured_at: datetime) -> float:
    """近 24h（含当前）排便次数 → 次/24h。"""
    start = captured_at - timedelta(hours=24)
    return float(
        db.query(func.count(AnalysisRecord.id))
        .filter(
            AnalysisRecord.device_id == device_id,
            AnalysisRecord.captured_at >= start,
            AnalysisRecord.captured_at <= captured_at,
        )
        .scalar()
        or 0
    )


# ---------- 创建记录 ----------
def create_analysis(
    db: Session,
    device_id: str,
    timestamp_ms: int,
    weight_g: Optional[float],
    image_path: str,
) -> Tuple[str, str]:
    """入库一条 pending 记录，返回 (analysis_id, status)。"""
    analysis_id = str(uuid.uuid4())
    captured_at = _ts_ms_to_datetime(timestamp_ms)

    _ensure_device(db, device_id)
    record = AnalysisRecord(
        analysis_id=analysis_id,
        device_id=device_id,
        captured_at=captured_at,
        weight_g=weight_g,
        image_path=image_path,
        status="pending",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return analysis_id, "pending"


# ---------- 后台分析（钩子接入点）----------
def run_analysis_background(session_factory: sessionmaker, analysis_id: str) -> None:
    """后台任务：调用 ai_analyzer.analyze 并回写结果。

    使用独立 DB session（请求 session 已关闭）。
    状态流：pending → processing → completed / failed。
    """
    import asyncio

    db = session_factory()
    try:
        record = (
            db.query(AnalysisRecord)
            .filter(AnalysisRecord.analysis_id == analysis_id)
            .first()
        )
        if not record:
            return

        record.status = "processing"
        db.commit()

        # ===== AI 钩子：接入真实模型后这里会走真实管线 =====
        result = asyncio.run(ai_analyzer.analyze(record.image_path))

        record.health_score = result.health_score
        record.has_blood = result.has_blood
        record.has_mucus = result.has_mucus
        record.color = result.color
        record.shape = result.shape
        record.advice = result.advice
        record.raw_features = result.raw_features
        record.foreign_objects = result.foreign_objects
        record.frequency = _frequency_for(db, record.device_id, record.captured_at)
        record.status = "completed"
        db.flush()

        create_alerts_for_analysis(db, record)
        db.commit()
    except Exception as e:  # noqa: BLE001 — 后台任务兜底，避免拖垮进程
        db.rollback()
        record = (
            db.query(AnalysisRecord)
            .filter(AnalysisRecord.analysis_id == analysis_id)
            .first()
        )
        if record:
            record.status = "failed"
            record.error_message = str(e)
            db.commit()
    finally:
        db.close()


# ---------- 查询详情 ----------
def get_analysis_detail(db: Session, analysis_id: str) -> Optional[AnalysisRecord]:
    return (
        db.query(AnalysisRecord)
        .filter(AnalysisRecord.analysis_id == analysis_id)
        .first()
    )


# ---------- 历史记录分页 ----------
def list_records(
    db: Session,
    device_id: Optional[str] = None,
    status: Optional[str] = None,
    has_blood: Optional[bool] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    page: int = 1,
    page_size: int = 20,
) -> Tuple[List[AnalysisRecord], int]:
    q = db.query(AnalysisRecord)
    if device_id:
        q = q.filter(AnalysisRecord.device_id == device_id)
    if status:
        q = q.filter(AnalysisRecord.status == status)
    if has_blood is not None:
        q = q.filter(AnalysisRecord.has_blood.is_(has_blood))
    if start_time:
        q = q.filter(AnalysisRecord.captured_at >= start_time)
    if end_time:
        q = q.filter(AnalysisRecord.captured_at < end_time)

    total = q.count()
    items = (
        q.order_by(desc(AnalysisRecord.captured_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return items, total


# ---------- 趋势 ----------
def get_trend(db: Session, device_id: str, days: int) -> Dict[str, Any]:
    if days <= 0 or days > 30:
        raise Err.bad_request("days must be between 1 and 30")

    # 窗口按东八区自然日：今天往前 days 天（含今天），用 UTC 时刻与 DB 比较
    now_local = now_shanghai()
    start_local = (now_local - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start_utc = start_local.astimezone(timezone.utc)
    end_utc = now_local.astimezone(timezone.utc)

    # 取窗口内全部记录，在 Python 层按东八区日期聚合
    # （避免 SQLite/MySQL 的 date() 函数对带时区时间的解析歧义）
    rows = (
        db.query(
            AnalysisRecord.captured_at,
            AnalysisRecord.health_score,
            AnalysisRecord.has_blood,
            AnalysisRecord.has_mucus,
            AnalysisRecord.foreign_objects,
        )
        .filter(
            AnalysisRecord.device_id == device_id,
            AnalysisRecord.captured_at >= start_utc,
            AnalysisRecord.captured_at <= end_utc,
        )
        .all()
    )

    by_date: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        local_date = as_shanghai(r.captured_at).strftime("%Y-%m-%d")
        b = by_date.setdefault(
            local_date,
            {"count": 0, "scores": [], "blood": 0, "mucus": 0, "foreign_objects": 0},
        )
        b["count"] += 1
        if r.health_score is not None:
            b["scores"].append(r.health_score)
        if r.has_blood:
            b["blood"] += 1
        if r.has_mucus:
            b["mucus"] += 1
        fo = r.foreign_objects
        if isinstance(fo, dict) and fo.get("detected"):
            b["foreign_objects"] += 1

    # 生成连续 days 个数据点（含今天），空白天补零，保证前端日期轴连续
    points: List[Dict[str, Any]] = []
    for i in range(days - 1, -1, -1):
        d_str = (now_local - timedelta(days=i)).strftime("%Y-%m-%d")
        b = by_date.get(
            d_str,
            {"count": 0, "scores": [], "blood": 0, "mucus": 0, "foreign_objects": 0},
        )
        scores = b["scores"]
        avg_score = round(sum(scores) / len(scores), 2) if scores else None
        points.append(
            {
                "date": d_str,
                "count": b["count"],
                "avg_score": avg_score,
                "has_blood_count": b["blood"],
                "has_mucus_count": b["mucus"],
                "foreign_objects_count": b["foreign_objects"],
                "frequency": float(b["count"]),
            }
        )

    # 汇总
    scored = [p["avg_score"] for p in points if p["avg_score"] is not None]
    avg_score = round(sum(scored) / len(scored), 2) if scored else None
    min_score = (
        min(int(p["avg_score"]) for p in points if p["avg_score"] is not None)
        if scored
        else None
    )
    abnormal_count = sum(
        1 for p in points if p["has_blood_count"] > 0 or p["has_mucus_count"] > 0
    )

    # 趋势方向：前半段 vs 后半段均分
    mid = len(points) // 2
    first = [p["avg_score"] for p in points[:mid] if p["avg_score"] is not None]
    second = [p["avg_score"] for p in points[mid:] if p["avg_score"] is not None]
    if first and second:
        f_avg = sum(first) / len(first)
        s_avg = sum(second) / len(second)
        if s_avg > f_avg + 1:
            direction = "up"
        elif s_avg < f_avg - 1:
            direction = "down"
        else:
            direction = "flat"
    else:
        direction = "flat"

    return {
        "device_id": device_id,
        "days": days,
        "points": points,
        "summary": {
            "avg_score": avg_score,
            "abnormal_count": abnormal_count,
            "min_score": min_score,
            "trend_direction": direction,
        },
    }
