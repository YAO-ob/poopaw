"""运行时配置接口：VLM API Key / 模型可在前端修改并立即生效，无需重启。

对齐 API.md 第 10 节。密钥明文绝不返回，仅返回脱敏值。
"""
from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from app.ai import vlm
from app.core.response import ApiResponse

router = APIRouter(prefix="/settings")


class VlmConfigIn(BaseModel):
    """保存 / 测试 VLM 配置的请求体：字段均可选，None 表示不修改/用当前值。"""

    api_base: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None


def _public_config() -> dict:
    """构造对外暴露的 VLM 配置视图（不含明文 key）。"""
    cfg = vlm.get_vlm_config()
    return {
        "configured": bool(cfg["api_key"]),
        "source": cfg["source"],
        "api_base": cfg["base_url"],
        "model": cfg["model"],
        "api_key_masked": vlm.mask_key(cfg["api_key"]),
    }


@router.get("/vlm")
def get_vlm_settings():
    """查询当前 VLM 配置（脱敏）。"""
    return ApiResponse.ok(_public_config())


@router.post("/vlm")
def save_vlm_settings(body: VlmConfigIn):
    """保存运行时 VLM 配置；空串 "" 表示清除对应字段（回退到环境变量）。"""
    runtime = vlm._load_runtime_config()

    for field in ("api_base", "api_key", "model"):
        value = getattr(body, field)
        if value is None:
            continue  # 未传，保留原值
        value = value.strip()
        if value == "":
            runtime.pop(field, None)  # 清除 → 回退 env
        else:
            runtime[field] = value

    vlm._write_runtime_config(runtime)
    return ApiResponse.ok(_public_config())


@router.post("/vlm/test")
def test_vlm_settings(body: VlmConfigIn):
    """测试 VLM 连通性：用指定配置（未传则用当前已保存配置）发一条最小请求。

    不保存任何东西。无 key 时 ok=false, error="no_api_key"。
    """
    cur = vlm.get_vlm_config()
    api_key = body.api_key if body.api_key is not None else cur["api_key"]
    api_base = body.api_base if body.api_base is not None else cur["base_url"]
    model = body.model if body.model is not None else cur["model"]

    api_key = (api_key or "").strip()
    api_base = (api_base or "").strip()
    model = (model or "").strip() or cur["model"]

    if not api_key:
        return ApiResponse.ok(
            {"ok": False, "model": model, "latency_ms": 0, "error": "no_api_key"}
        )

    try:
        from openai import OpenAI  # type: ignore
    except Exception as e:  # noqa: BLE001
        return ApiResponse.ok(
            {
                "ok": False,
                "model": model,
                "latency_ms": 0,
                "error": f"import_openai_failed: {type(e).__name__}: {e}",
            }
        )

    try:
        client = OpenAI(
            api_key=api_key,
            base_url=api_base or None,
            timeout=cur["timeout"],
        )
        t0 = time.time()
        client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=5,
        )
        latency_ms = int((time.time() - t0) * 1000)
        return ApiResponse.ok(
            {"ok": True, "model": model, "latency_ms": latency_ms, "error": None}
        )
    except Exception as e:  # noqa: BLE001
        return ApiResponse.ok(
            {
                "ok": False,
                "model": model,
                "latency_ms": 0,
                "error": f"{type(e).__name__}: {str(e)[:300]}",
            }
        )
