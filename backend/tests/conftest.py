"""pytest 全局 fixture：隔离的临时 SQLite，每用例清表。"""
import os
import tempfile

# 必须在导入 app 之前设定测试 DB 路径（后台任务的 SessionLocal 也走同一路径）
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DB_TYPE"] = "sqlite"
os.environ["DB_PATH"] = _tmp_db.name
TEST_DB_PATH = _tmp_db.name

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.core.database import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Alert, AnalysisRecord, Device, HealthProfile  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_tables_once():
    init_db()
    yield
    try:
        os.unlink(TEST_DB_PATH)
    except OSError:
        pass


@pytest.fixture()
def client():
    """每个用例前清空全部表，返回 TestClient（后台任务内联执行）。"""
    db = SessionLocal()
    for model in (Alert, AnalysisRecord, Device, HealthProfile):
        db.execute(delete(model))
    db.commit()
    db.close()
    with TestClient(app) as c:
        yield c
