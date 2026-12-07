"""时区工具：统一业务时区为东八区（Asia/Shanghai）。

DB 存储一律用 UTC（无时区字段在 SQLite 上也按 UTC 解释），
对外出参与按天聚合统一转东八区，保证国内用户看到的时间/日期正确。
"""
from datetime import datetime, timedelta, timezone

# 东八区固定偏移（不依赖系统 tzdata，Windows 也可用）
SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def as_shanghai(dt: datetime) -> datetime:
    """把任意 datetime 转成东八区时间；naive 时间按 UTC 解释。"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(SHANGHAI_TZ)


def now_shanghai() -> datetime:
    """返回当前东八区时间（带时区）。"""
    return datetime.now(SHANGHAI_TZ)
