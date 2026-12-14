"""VLM 运行时配置接口测试：不联网，配置文件隔离到 tmp_path。"""
import json

import pytest

from app.ai import vlm


@pytest.fixture
def isolated_runtime(tmp_path, monkeypatch):
    """把运行时配置文件重定向到 tmp，并强制 env fallback 为空，使 source 判断确定。"""
    p = tmp_path / "vlm_runtime.json"
    monkeypatch.setattr(vlm, "_RUNTIME_CONFIG_PATH", p)
    monkeypatch.setattr(vlm, "_API_KEY", "")
    monkeypatch.setattr(vlm, "_API_BASE", "https://env.example/v1")
    monkeypatch.setattr(vlm, "_MODEL", "env-model")
    return p


# ---------- mask_key ----------
def test_mask_key_long():
    assert vlm.mask_key("sk-abcdefghij") == "sk-a***ghij"


def test_mask_key_short():
    assert vlm.mask_key("abc") == "***"


def test_mask_key_empty_or_none():
    assert vlm.mask_key("") is None
    assert vlm.mask_key(None) is None


# ---------- _load_runtime_config ----------
def test_load_runtime_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(vlm, "_RUNTIME_CONFIG_PATH", tmp_path / "nope.json")
    assert vlm._load_runtime_config() == {}


def test_load_runtime_corrupt(tmp_path, monkeypatch):
    p = tmp_path / "bad.json"
    p.write_text("{not valid json", encoding="utf-8")
    monkeypatch.setattr(vlm, "_RUNTIME_CONFIG_PATH", p)
    assert vlm._load_runtime_config() == {}


# ---------- GET /api/settings/vlm ----------
def test_get_no_key(client, isolated_runtime):
    r = client.get("/api/settings/vlm")
    assert r.status_code == 200
    d = r.json()["data"]
    assert d["configured"] is False
    assert d["source"] == "none"
    assert d["api_key_masked"] is None
    assert set(d) == {"configured", "source", "api_base", "model", "api_key_masked"}


def test_get_never_returns_plaintext(client, isolated_runtime):
    client.post("/api/settings/vlm", json={"api_key": "sk-secretkey123"})
    r = client.get("/api/settings/vlm")
    assert "sk-secretkey123" not in r.text  # 响应体绝无明文
    d = r.json()["data"]
    assert d["configured"] is True
    assert d["source"] == "runtime"
    assert d["api_key_masked"] == "sk-s***y123"
    assert "api_key" not in d  # 没有明文字段


def test_source_env(client, tmp_path, monkeypatch):
    monkeypatch.setattr(vlm, "_RUNTIME_CONFIG_PATH", tmp_path / "v.json")
    monkeypatch.setattr(vlm, "_API_KEY", "sk-envkey0000")
    r = client.get("/api/settings/vlm")
    d = r.json()["data"]
    assert d["source"] == "env"
    assert d["configured"] is True
    assert d["api_key_masked"] == "sk-e***0000"


# ---------- POST /api/settings/vlm 保存 ----------
def test_post_save_writes_file(client, isolated_runtime):
    r = client.post("/api/settings/vlm", json={"api_key": "sk-kkkkkkkk", "model": "gpt-4o"})
    d = r.json()["data"]
    assert d["configured"] is True
    assert d["model"] == "gpt-4o"
    assert d["source"] == "runtime"

    data = json.loads(isolated_runtime.read_text(encoding="utf-8"))
    assert data["api_key"] == "sk-kkkkkkkk"
    assert data["model"] == "gpt-4o"


def test_post_save_takes_effect_immediately(client, isolated_runtime):
    """保存后 get_vlm_config() 立即返回 runtime 值（不重启）。"""
    assert vlm.get_vlm_config()["api_key"] == ""
    client.post("/api/settings/vlm", json={"api_key": "sk-runtime001", "model": "rt-model"})
    cfg = vlm.get_vlm_config()
    assert cfg["api_key"] == "sk-runtime001"
    assert cfg["model"] == "rt-model"
    assert cfg["source"] == "runtime"


def test_post_clear_with_empty_string(client, isolated_runtime):
    client.post("/api/settings/vlm", json={"api_key": "sk-aaaaaaaa", "model": "m1"})
    r = client.post("/api/settings/vlm", json={"api_key": ""})
    d = r.json()["data"]
    assert d["configured"] is False
    assert d["source"] == "none"  # env 被强制为空
    data = json.loads(isolated_runtime.read_text(encoding="utf-8"))
    assert "api_key" not in data
    assert data.get("model") == "m1"  # 未传的字段保留


def test_post_partial_update_preserves_others(client, isolated_runtime):
    client.post("/api/settings/vlm", json={"api_key": "sk-aaaaaaaa", "model": "m1"})
    r = client.post("/api/settings/vlm", json={"model": "m2"})
    d = r.json()["data"]
    assert d["model"] == "m2"
    assert d["configured"] is True  # key 未受影响
    assert d["api_key_masked"] is not None


# ---------- POST /api/settings/vlm/test（无 key → 不联网）----------
def test_test_endpoint_no_key(client, isolated_runtime):
    r = client.post("/api/settings/vlm/test", json={})
    assert r.status_code == 200  # 失败也 200，不是错误
    d = r.json()["data"]
    assert d["ok"] is False
    assert d["error"] == "no_api_key"
    assert set(d) == {"ok", "model", "latency_ms", "error"}
