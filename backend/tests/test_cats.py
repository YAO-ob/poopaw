"""猫咪档案接口测试：对齐 API.md 第 8 节。"""
import uuid

import pytest
from sqlalchemy import create_engine, inspect, text

from app.ai.chat import build_cat_profile
from app.core.config import get_settings
from app.core.database import SessionLocal, _ensure_health_profile_columns
from app.models import HealthProfile

# 1x1 PNG（仅用于通过上传类型校验，不会被解码）
PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c63600000020001e221bc330000000049454e44ae426082"
)

CAT_FIELDS = {
    "cat_id", "cat_name", "device_id", "age_months", "gender", "breed",
    "baseline_color", "baseline_shape", "baseline_weight_g", "notes",
    "avatar_url", "created_at", "updated_at",
}


def _make_profile(device_id="DEV-CAT", **overrides):
    defaults = dict(
        cat_id=uuid.uuid4().hex,
        cat_name="橘子",
        device_id=device_id,
        age_months=24,
        gender="male",
        breed="英短",
        baseline_color="棕色",
        baseline_shape="成形",
        baseline_weight_g=45,
        notes="肠胃敏感",
        avatar_url=None,
    )
    defaults.update(overrides)
    p = HealthProfile(**defaults)
    db = SessionLocal()
    db.add(p)
    db.commit()
    db.refresh(p)
    cid = p.cat_id
    db.close()
    return cid


# ---------- 新建 ----------
def test_create_cat(client):
    r = client.post(
        "/api/cats",
        json={"cat_name": "橘子", "device_id": "DEV-C1", "age_months": 24, "gender": "male"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert CAT_FIELDS <= set(data), f"missing: {CAT_FIELDS - set(data)}"
    assert data["cat_name"] == "橘子"
    assert data["device_id"] == "DEV-C1"
    assert data["age_months"] == 24
    assert data["gender"] == "male"
    # cat_id 由后端生成，前端不传
    assert isinstance(data["cat_id"], str) and data["cat_id"]


def test_create_cat_with_avatar_url(client):
    r = client.post(
        "/api/cats",
        json={"cat_name": "奶盖", "avatar_url": "/uploads/cats/abc.png"},
    )
    assert r.status_code == 200
    assert r.json()["data"]["avatar_url"] == "/uploads/cats/abc.png"


# ---------- 列表 ----------
def test_list_cats(client):
    _make_profile("DEV-LIST", cat_name="A")
    _make_profile("DEV-LIST", cat_name="B")
    _make_profile("DEV-OTHER", cat_name="C")

    r = client.get("/api/cats")
    assert r.status_code == 200
    items = r.json()["data"]
    assert isinstance(items, list)
    assert len([i for i in items if i["device_id"] == "DEV-LIST"]) >= 2
    assert all(CAT_FIELDS <= set(i) for i in items)

    # 按 device_id 过滤
    r2 = client.get("/api/cats?device_id=DEV-OTHER")
    items2 = r2.json()["data"]
    assert all(i["device_id"] == "DEV-OTHER" for i in items2)
    assert len(items2) >= 1


# ---------- 详情 ----------
def test_get_cat(client):
    cid = _make_profile("DEV-G", cat_name="详情猫")
    r = client.get(f"/api/cats/{cid}")
    assert r.status_code == 200
    assert r.json()["data"]["cat_id"] == cid
    assert r.json()["data"]["cat_name"] == "详情猫"


def test_get_cat_not_found(client):
    r = client.get("/api/cats/does-not-exist")
    assert r.status_code == 404
    assert r.json()["code"] == 40400


# ---------- 更新 ----------
def test_update_cat(client):
    cid = _make_profile("DEV-U", cat_name="旧名", age_months=12)
    r = client.put(f"/api/cats/{cid}", json={"cat_name": "新名", "notes": "刚改的"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["cat_name"] == "新名"
    assert data["notes"] == "刚改的"
    # 未传字段保持原值
    assert data["age_months"] == 12


def test_update_cat_not_found(client):
    r = client.put("/api/cats/nope", json={"cat_name": "x"})
    assert r.status_code == 404
    assert r.json()["code"] == 40400


# ---------- 删除 ----------
def test_delete_cat(client):
    cid = _make_profile("DEV-D")
    r = client.delete(f"/api/cats/{cid}")
    assert r.status_code == 200
    body = r.json()
    assert body["data"] == {"cat_id": cid, "deleted": True}
    # 再查 404
    assert client.get(f"/api/cats/{cid}").status_code == 404


def test_delete_cat_not_found(client):
    r = client.delete("/api/cats/nope")
    assert r.status_code == 404
    assert r.json()["code"] == 40400


# ---------- 头像上传 ----------
def test_upload_cat_avatar(client):
    r = client.post(
        "/api/cats/avatar",
        files={"file": ("avatar.png", PNG_BYTES, "image/png")},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert set(data) == {"avatar_url"}
    avatar_url = data["avatar_url"]
    assert avatar_url.startswith("/uploads/cats/")

    # 通过 /uploads 静态目录能访问到
    r2 = client.get(avatar_url)
    assert r2.status_code == 200
    assert len(r2.content) == len(PNG_BYTES)

    # 清理测试产生的文件，避免污染项目
    filename = avatar_url.rsplit("/", 1)[-1]
    fpath = get_settings().upload_dir_path / "cats" / filename
    if fpath.exists():
        fpath.unlink()


def test_upload_cat_avatar_unsupported_type(client):
    r = client.post(
        "/api/cats/avatar",
        files={"file": ("x.txt", b"hello", "text/plain")},
    )
    assert r.status_code == 400
    assert r.json()["code"] == 40000


def test_upload_cat_avatar_empty_file(client):
    r = client.post(
        "/api/cats/avatar",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert r.status_code == 400
    assert r.json()["code"] == 40000


# ---------- by-device ----------
def test_get_cat_by_device_found(client):
    cid = _make_profile("DEV-BD", cat_name="设备猫")
    r = client.get("/api/cats/by-device/DEV-BD")
    assert r.status_code == 200
    assert r.json()["data"]["cat_id"] == cid


def test_get_cat_by_device_not_found_returns_null(client):
    r = client.get("/api/cats/by-device/DEV-NOPE")
    assert r.status_code == 200  # 不是错误
    assert r.json()["code"] == 0
    assert r.json()["data"] is None


# ---------- 校验失败 422 ----------
def test_validation_cat_name_blank(client):
    r = client.post("/api/cats", json={"cat_name": "   "})
    assert r.status_code == 422
    assert r.json()["code"] == 42200


def test_validation_cat_name_too_long(client):
    r = client.post("/api/cats", json={"cat_name": "x" * 33})
    assert r.status_code == 422
    assert r.json()["code"] == 42200


def test_validation_age_months_negative(client):
    r = client.post("/api/cats", json={"cat_name": "x", "age_months": -1})
    assert r.status_code == 422
    assert r.json()["code"] == 42200


def test_validation_gender_invalid(client):
    r = client.post("/api/cats", json={"cat_name": "x", "gender": "alien"})
    assert r.status_code == 422
    assert r.json()["code"] == 42200


def test_validation_baseline_weight_negative(client):
    r = client.post("/api/cats", json={"cat_name": "x", "baseline_weight_g": -5})
    assert r.status_code == 422
    assert r.json()["code"] == 42200


# ---------- AI 助手：档案摘要 ----------
def test_build_cat_profile_summary():
    cid = _make_profile(
        "DEV-AI",
        cat_name="橘子",
        age_months=24,
        gender="male",
        breed="英短",
        baseline_color="棕色",
        baseline_shape="成形",
        baseline_weight_g=45,
        notes="肠胃敏感",
    )
    db = SessionLocal()
    try:
        summary = build_cat_profile(db, "DEV-AI")
    finally:
        db.close()
    assert summary is not None
    assert "猫咪档案" in summary
    assert "橘子" in summary
    assert "2岁" in summary
    assert "公猫" in summary
    assert "英短" in summary
    assert "棕色" in summary and "成形" in summary
    assert "45" in summary
    assert "肠胃敏感" in summary


def test_build_cat_profile_missing_fields_skipped():
    _make_profile(
        "DEV-AI2",
        cat_name="无资料猫",
        age_months=None,
        gender=None,
        breed=None,
        baseline_color=None,
        baseline_shape=None,
        baseline_weight_g=None,
        notes=None,
    )
    db = SessionLocal()
    try:
        summary = build_cat_profile(db, "DEV-AI2")
        assert summary is not None
        assert "无资料猫" in summary
        assert "基线" not in summary  # 没基线就不写
        assert "备注" not in summary
        # 无 device / 无档案 → None
        assert build_cat_profile(db, None) is None
        assert build_cat_profile(db, "DEV-EMPTY") is None
    finally:
        db.close()


# ---------- 数据库：老库补列幂等性 ----------
def test_ensure_avatar_column_adds_to_existing_table(tmp_path):
    """已存在的 health_profiles 表（无 avatar_url）应被补上该列，且重复调用不报错。"""
    db_file = tmp_path / "old.db"
    eng = create_engine(f"sqlite:///{db_file}")
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE health_profiles ("
                "id INTEGER PRIMARY KEY, cat_id VARCHAR(64), cat_name VARCHAR(64)"
                ")"
            )
        )

    # 确认初始无 avatar_url
    cols_before = {c["name"] for c in inspect(eng).get_columns("health_profiles")}
    assert "avatar_url" not in cols_before

    # 第一次调用：补列
    _ensure_health_profile_columns(eng)
    cols_after = {c["name"] for c in inspect(eng).get_columns("health_profiles")}
    assert "avatar_url" in cols_after

    # 第二次调用：幂等，不报错
    _ensure_health_profile_columns(eng)
    cols_after2 = {c["name"] for c in inspect(eng).get_columns("health_profiles")}
    assert "avatar_url" in cols_after2


def test_ensure_avatar_column_no_table_noop(tmp_path):
    """表不存在时函数直接返回，不抛异常。"""
    db_file = tmp_path / "empty.db"
    eng = create_engine(f"sqlite:///{db_file}")
    _ensure_health_profile_columns(eng)  # 不应抛
    assert inspect(eng).get_table_names() == []
