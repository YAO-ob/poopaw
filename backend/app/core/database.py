"""数据库引擎 / 会话 / 模型基类。"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

# SQLite 需要 check_same_thread=False 以兼容 FastAPI 多线程/后台任务
connect_args = (
    {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
)

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    echo=False,
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：每个请求一个 Session，请求结束自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_health_profile_columns(engine) -> None:
    """幂等补列：create_all 不会修改已存在表的结构，用 inspector 兜底给老库补列。

    项目实际靠 init_db() 的 create_all 演进 schema（Alembic 初始迁移已落后于模型），
    因此新列必须在这里确保已存在的库也能加上，不能只对空库生效。
    """
    from sqlalchemy import inspect as _sa_inspect, text

    insp = _sa_inspect(engine)
    if "health_profiles" not in insp.get_table_names():
        return  # 表都还没建，create_all 会按最新模型建（含新列）
    cols = {c["name"] for c in insp.get_columns("health_profiles")}
    with engine.begin() as conn:
        if "avatar_url" not in cols:
            conn.execute(
                text("ALTER TABLE health_profiles ADD COLUMN avatar_url VARCHAR(512)")
            )


def _ensure_analysis_record_columns(engine) -> None:
    """幂等补列：给已存在的 analysis_records 表补 foreign_objects（老库升级）。

    同 _ensure_health_profile_columns：create_all 不改已有表结构，新列靠这里兜底。
    """
    from sqlalchemy import inspect as _sa_inspect, text

    insp = _sa_inspect(engine)
    if "analysis_records" not in insp.get_table_names():
        return  # 表都还没建，create_all 会按最新模型建（含新列）
    cols = {c["name"] for c in insp.get_columns("analysis_records")}
    with engine.begin() as conn:
        if "foreign_objects" not in cols:
            conn.execute(
                text("ALTER TABLE analysis_records ADD COLUMN foreign_objects JSON")
            )


def init_db() -> None:
    """开发环境一键建表（生产请用 Alembic 迁移）。"""
    # 确保所有模型被导入，否则 metadata 为空
    from app.models import (  # noqa: F401
        device,
        analysis_record,
        alert,
        health_profile,
        cat_diary,
    )

    Base.metadata.create_all(bind=engine)

    # create_all 不改已有表的列；这里兜底给已存在的库补新列
    _ensure_health_profile_columns(engine)
    _ensure_analysis_record_columns(engine)

    # 服务重启兜底：把上次中断残留的 processing 记录标记为 failed，避免永久卡死
    from sqlalchemy import update as _sa_update

    from app.models.analysis_record import AnalysisRecord

    with SessionLocal() as _db:
        _db.execute(
            _sa_update(AnalysisRecord)
            .where(AnalysisRecord.status == "processing")
            .values(status="failed", error_message="interrupted by service restart")
        )
        _db.commit()
