"""API 契约测试：验证接口字段、类型、错误码与 API.md 一致。"""
import time
import uuid

from app.core.database import SessionLocal
from app.models import Alert

# 1x1 PNG（仅用于通过上传类型校验，不会被解码）
PNG_BYTES = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000a49444154789c63600000020001e221bc330000000049454e44ae426082"
)


def _upload(client, device_id: str = "DEV-TEST", weight_g: str = "42.5"):
    return client.post(
        "/api/upload",
        files={"file": ("sample.png", PNG_BYTES, "image/png")},
        data={
            "device_id": device_id,
            "timestamp": str(int(time.time() * 1000)),
            "weight_g": weight_g,
        },
    )


def _poll_detail(client, analysis_id: str, timeout: float = 3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = client.get(f"/api/analysis/{analysis_id}")
        assert r.status_code == 200, r.text
        detail = r.json()["data"]
        if detail["status"] in ("completed", "failed"):
            return detail
        time.sleep(0.1)
    raise AssertionError("analysis did not reach terminal status")


# ---------- 健康检查 ----------
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    assert body["data"]["status"] == "up"


# ---------- 上传 + 详情（契约字段）----------
def test_upload_and_detail_contract(client):
    r = _upload(client, device_id="DEV-TEST")
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    data = body["data"]
    assert {"analysis_id", "status", "device_id"} <= set(data)
    assert data["device_id"] == "DEV-TEST"
    assert isinstance(data["analysis_id"], str)

    detail = _poll_detail(client, data["analysis_id"])
    assert detail["status"] == "completed"

    expected_fields = {
        "analysis_id", "device_id", "status", "captured_at", "weight_g",
        "health_score", "has_blood", "has_mucus", "color", "shape",
        "frequency", "advice", "raw_features", "error_message", "created_at",
    }
    assert expected_fields <= set(detail), f"missing: {expected_fields - set(detail)}"
    assert isinstance(detail["health_score"], int)
    assert 0 <= detail["health_score"] <= 100
    assert isinstance(detail["has_blood"], bool)
    assert isinstance(detail["has_mucus"], bool)
    assert isinstance(detail["raw_features"], dict)
    assert isinstance(detail["frequency"], float)


# ---------- 历史记录 ----------
def test_records_pagination(client):
    _upload(client, device_id="DEV-REC")
    _upload(client, device_id="DEV-REC")

    r = client.get("/api/records?page=1&page_size=20&device_id=DEV-REC")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["total"] >= 2
    assert data["page"] == 1
    assert data["page_size"] == 20
    item = data["items"][0]
    expected = {"analysis_id", "device_id", "captured_at", "status",
                "health_score", "has_blood", "has_mucus", "color", "shape"}
    assert expected <= set(item)


# ---------- 趋势 ----------
def test_trend_contract(client):
    _upload(client, device_id="DEV-TREND")
    r = client.get("/api/trend?device_id=DEV-TREND&days=7")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["device_id"] == "DEV-TREND"
    assert data["days"] == 7
    assert isinstance(data["points"], list)
    assert len(data["points"]) == 7
    p = data["points"][0]
    assert {"date", "count", "avg_score", "has_blood_count",
            "has_mucus_count", "frequency"} <= set(p)
    s = data["summary"]
    assert {"avg_score", "abnormal_count", "min_score", "trend_direction"} <= set(s)
    assert s["trend_direction"] in {"up", "down", "flat"}


# ---------- 告警 查询 + 确认 + 重复确认冲突 ----------
def test_alert_list_and_confirm(client):
    db = SessionLocal()
    alert = Alert(
        alert_id=str(uuid.uuid4()),
        device_id="DEV-ALERT",
        type="blood",
        level="critical",
        message="粪便疑似带血",
    )
    db.add(alert)
    db.commit()
    alert_id = alert.alert_id
    db.close()

    # list
    r = client.post("/api/alert", json={"action": "list", "page": 1, "page_size": 20})
    assert r.status_code == 200
    data = r.json()["data"]
    assert any(i["alert_id"] == alert_id for i in data["items"])

    # confirm
    r2 = client.post("/api/alert", json={"action": "confirm", "alert_id": alert_id})
    assert r2.status_code == 200
    d2 = r2.json()["data"]
    assert d2["is_confirmed"] is True
    assert d2["confirmed_at"]

    # 重复确认 -> 409
    r3 = client.post("/api/alert", json={"action": "confirm", "alert_id": alert_id})
    assert r3.status_code == 409
    assert r3.json()["code"] == 40900


# ---------- 错误码 ----------
def test_analysis_not_found(client):
    r = client.get("/api/analysis/does-not-exist")
    assert r.status_code == 404
    assert r.json()["code"] == 40400


def test_upload_unsupported_type(client):
    r = client.post(
        "/api/upload",
        files={"file": ("x.txt", b"hello", "text/plain")},
        data={"device_id": "D", "timestamp": "1"},
    )
    assert r.status_code == 400
    assert r.json()["code"] == 40000


def test_alert_confirm_missing_id(client):
    r = client.post("/api/alert", json={"action": "confirm"})
    assert r.status_code == 422
    assert r.json()["code"] == 42200
