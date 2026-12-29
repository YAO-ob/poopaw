"""设备 WiFi 配置接口测试：用 monkeypatch 模拟设备，不依赖真实 ESP32/局域网。"""
import pytest

from app.services import device_wifi


def test_status_online(client, monkeypatch):
    monkeypatch.setattr(
        device_wifi,
        "get_status",
        lambda device_id=None: {
            "online": True,
            "device_id": "LITTER-001",
            "mode": "sta",
            "connected": True,
            "ssid": "LIU",
            "rssi": -52,
            "ip": "192.168.32.217",
            "saved": False,
        },
    )
    r = client.get("/api/settings/wifi")
    assert r.status_code == 200
    env = r.json()
    assert env["code"] == 0
    assert env["data"]["online"] is True
    assert env["data"]["ssid"] == "LIU"
    assert env["data"]["saved"] is False


def test_status_offline_returns_200(client, monkeypatch):
    monkeypatch.setattr(
        device_wifi, "get_status", lambda device_id=None: {"online": False, "device_id": device_id}
    )
    r = client.get("/api/settings/wifi")
    assert r.status_code == 200
    assert r.json()["code"] == 0
    assert r.json()["data"] == {"online": False, "device_id": None}


def test_status_passes_device_id(client, monkeypatch):
    monkeypatch.setattr(
        device_wifi,
        "get_status",
        lambda device_id=None: {"online": False, "device_id": device_id},
    )
    r = client.get("/api/settings/wifi", params={"device_id": "LITTER-001"})
    assert r.json()["data"]["device_id"] == "LITTER-001"


def test_scan_ok_keeps_utf8_ssid(client, monkeypatch):
    networks = [
        {"ssid": "湘缘养生馆", "rssi": -84, "secure": True},
        {"ssid": "LIU", "rssi": -52, "secure": True},
    ]
    monkeypatch.setattr(device_wifi, "scan", lambda device_id=None: {"networks": networks})
    r = client.post("/api/settings/wifi/scan")
    assert r.status_code == 200
    assert r.json()["code"] == 0
    assert r.json()["data"]["networks"] == networks


def test_scan_offline_maps_to_50300(client, monkeypatch):
    def _boom(device_id=None):
        raise device_wifi.DeviceOfflineError("设备不在线：局域网 mDNS 未发现设备")

    monkeypatch.setattr(device_wifi, "scan", _boom)
    r = client.post("/api/settings/wifi/scan")
    assert r.status_code == 503
    env = r.json()
    assert env["code"] == 50300
    assert "设备不在线" in env["message"]
    assert env["data"] is None


def test_save_ok_forwards_credentials(client, monkeypatch):
    captured = {}

    def _save(ssid, password="", device_id=None):
        captured.update(ssid=ssid, password=password, device_id=device_id)
        return {"message": "配置已保存，正在重启连接"}

    monkeypatch.setattr(device_wifi, "save", _save)
    r = client.post("/api/settings/wifi", json={"ssid": "中文 WiFi", "password": "12345678"})
    assert r.status_code == 200
    env = r.json()
    assert env["code"] == 0
    assert env["data"] == {"message": "配置已保存，正在重启连接"}
    assert captured == {"ssid": "中文 WiFi", "password": "12345678", "device_id": None}
    # 响应绝不回显密码
    assert "12345678" not in r.text


def test_save_offline_maps_to_50300(client, monkeypatch):
    def _boom(ssid, password="", device_id=None):
        raise device_wifi.DeviceOfflineError("设备不在线：局域网 mDNS 未发现设备")

    monkeypatch.setattr(device_wifi, "save", _boom)
    r = client.post("/api/settings/wifi", json={"ssid": "LIU", "password": "12345678"})
    assert r.status_code == 503
    assert r.json()["code"] == 50300


def test_save_device_reject_maps_to_40000(client, monkeypatch):
    def _boom(ssid, password="", device_id=None):
        raise device_wifi.DeviceApiError("密码长度应为 8-63 位（或 64 位十六进制）", 400)

    monkeypatch.setattr(device_wifi, "save", _boom)
    r = client.post("/api/settings/wifi", json={"ssid": "LIU", "password": "123"})
    assert r.status_code == 400
    assert r.json()["code"] == 40000
    assert "密码长度" in r.json()["message"]


def test_save_validation_happens_before_network(client, monkeypatch):
    """SSID 超 32 字节（中文按 UTF-8 字节计）应在本地被拦截，不访问设备。"""
    called = {"n": 0}

    def _call(*args, **kwargs):
        called["n"] += 1
        raise AssertionError("_call_device should not be reached")

    monkeypatch.setattr(device_wifi, "_call_device", _call)
    long_ssid = "猫" * 11  # 33 bytes in UTF-8
    r = client.post("/api/settings/wifi", json={"ssid": long_ssid, "password": "12345678"})
    assert r.status_code == 400
    assert r.json()["code"] == 40000
    assert called["n"] == 0


def test_save_validation_password_lengths(client, monkeypatch):
    monkeypatch.setattr(
        device_wifi, "_call_device", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network"))
    )
    # 非空但不足 8 位 → 拒绝
    r = client.post("/api/settings/wifi", json={"ssid": "LIU", "password": "1234567"})
    assert r.status_code == 400
    # 空密码（开放网络）与 8 位密码应通过本地校验，进入设备调用后才会失败
    with pytest.raises(AssertionError):
        device_wifi.save("LIU", "")
    with pytest.raises(AssertionError):
        device_wifi.save("LIU", "12345678")
