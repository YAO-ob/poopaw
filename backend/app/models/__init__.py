"""模型聚合导出：确保 Alembic 与 init_db 能发现全部模型。"""
from app.models.base import Base, TimestampMixin
from app.models.device import Device
from app.models.analysis_record import AnalysisRecord
from app.models.alert import Alert
from app.models.health_profile import HealthProfile
from app.models.cat_diary import CatDiary

__all__ = [
    "Base",
    "TimestampMixin",
    "Device",
    "AnalysisRecord",
    "Alert",
    "HealthProfile",
    "CatDiary",
]
