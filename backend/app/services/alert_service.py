"""告警 service：生成、查询、确认。"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from sqlalchemy import and_, desc, func
from sqlalchemy.orm import Session

from app.core.response import Err
from app.models.alert import Alert
from app.models.analysis_record import AnalysisRecord


# ---------- 由分析结果生成告警 ----------
def create_alerts_for_analysis(db: Session, record: AnalysisRecord) -> List[Alert]:
    """根据一条已完成的分析记录生成告警（无异常则返回空列表）。"""
    alerts: List[Alert] = []

    def _add(alert_type: str, level: str, message: str) -> None:
        alerts.append(
            Alert(
                alert_id=str(uuid.uuid4()),
                analysis_id=record.analysis_id,
                device_id=record.device_id,
                type=alert_type,
                level=level,
                message=message,
            )
        )

    if record.has_blood:
        _add("blood", "critical", "粪便检测到疑似带血，请尽快就医。")
    if record.has_mucus:
        _add("mucus", "warning", "粪便带粘液，可能存在肠道炎症。")
    if record.color in {"black", "red", "yellow"}:
        _add("abnormal_color", "warning", f"粪便颜色异常（{record.color}），建议观察。")
    if record.health_score is not None and record.health_score < 60:
        _add("low_score", "warning", f"健康分偏低（{record.health_score}），请持续关注。")

    if alerts:
        db.add_all(alerts)
        db.flush()
    return alerts


# ---------- 查询 ----------
def list_alerts(
    db: Session,
    device_id: Optional[str] = None,
    level: Optional[str] = None,
    is_confirmed: Optional[bool] = None,
    page: int = 1,
    page_size: int = 20,
) -> Tuple[List[Alert], int]:
    q = db.query(Alert)
    if device_id:
        q = q.filter(Alert.device_id == device_id)
    if level:
        q = q.filter(Alert.level == level)
    if is_confirmed is not None:
        q = q.filter(Alert.is_confirmed.is_(is_confirmed))

    total = q.count()
    items = (
        q.order_by(desc(Alert.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return items, total


# ---------- 确认 ----------
def confirm_alert(db: Session, alert_id: str) -> Alert:
    alert = db.query(Alert).filter(Alert.alert_id == alert_id).first()
    if not alert:
        raise Err.not_found(f"alert not found: {alert_id}")
    if alert.is_confirmed:
        raise Err.conflict(f"alert already confirmed: {alert_id}")
    alert.is_confirmed = True
    alert.confirmed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert
