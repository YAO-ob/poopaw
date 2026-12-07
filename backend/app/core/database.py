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


def init_db() -> None:
    """开发环境一键建表（生产请用 Alembic 迁移）。"""
    # 确保所有模型被导入，否则 metadata 为空
    from app.models import device, analysis_record, alert, health_profile  # noqa: F401

    Base.metadata.create_all(bind=engine)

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
