"""多模态大模型（VLM）直判：OpenAI 兼容接口，图片 base64 + 结构化特征。

未配置 API Key / 调用失败 / 超时 / 解析失败 → 返回 (None, meta)，
管线降级到规则判断，保证接口不崩。

环境变量：
  VLM_API_BASE   OpenAI 兼容 base_url（默认 https://api.openai.com/v1）
  VLM_API_KEY    API 密钥（未设置则跳过 VLM）
  VLM_MODEL      模型名（默认 gpt-4o，可换 qwen-vl / glm-4v 等）
  VLM_TIMEOUT    单次请求超时秒数（默认 20）
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
from typing import Any, Dict, Optional, Tuple

_TIMEOUT = float(os.getenv("VLM_TIMEOUT", "20"))
_API_BASE = os.getenv("VLM_API_BASE", "https://api.openai.com/v1").strip()
_API_KEY = os.getenv("VLM_API_KEY", "").strip()
_MODEL = os.getenv("VLM_MODEL", "gpt-4o").strip()

_COLOR_SET = {"brown", "dark_brown", "black", "red", "yellow", "green", "white", "gray"}
_SHAPE_SET = {"normal", "soft", "liquid", "hard"}

_PROMPT = """你是一个兽医辅助 AI，正在分析猫砂盆中猫粪便的照片。
以下是计算机视觉提取的结构化特征（JSON）：
{features_json}

请结合图片内容与这些特征，判断猫粪便健康状况。只输出一个 JSON 对象，
不要输出 Markdown 代码块或任何解释文字，字段如下：
- health_score: 整数，0-100，越高越健康
- color: 字符串，取值 brown/dark_brown/black/red/yellow/green/white/gray
- shape: 字符串，取值 normal/soft/liquid/hard
- has_blood: 布尔值，是否疑似带血
- has_mucus: 布尔值，是否带粘液
- advice: 字符串，基于证据的简短中文建议（不超过 60 字）
- confidence: 浮点数，0-1，你对本次判断的置信度
"""

# 提取首个 {...} JSON 块（兼容 ```json 围栏与前后说明文字）
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _guess_mime(data: bytes) -> str:
    """根据文件头判断图片 MIME，未知格式回退 jpeg（多数 VLM 可容错）。"""
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data.startswith(b"BM"):
        return "image/bmp"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def _encode_image(image_path: str) -> Optional[Tuple[str, str]]:
    """返回 (base64, mime)，失败返回 None。"""
    try:
        with open(image_path, "rb") as f:
            data = f.read()
        if not data:
            return None
        return base64.b64encode(data).decode("ascii"), _guess_mime(data)
    except Exception:  # noqa: BLE001
        return None


def _parse_json(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    # 去掉可能的 markdown 围栏
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    m = _JSON_RE.search(text)
    if not m:
        return None
    candidate = m.group(0)
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        # 容忍尾随逗号
        try:
            return json.loads(re.sub(r",\s*([}\]])", r"\1", candidate))
        except json.JSONDecodeError:
            return None


def _validate(parsed: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    try:
        score = parsed.get("health_score")
        if not isinstance(score, (int, float)):
            return None
        score = int(round(float(score)))
        score = max(0, min(100, score))

        color = str(parsed.get("color", "")).strip().lower()
        color = color if color in _COLOR_SET else None
        shape = str(parsed.get("shape", "")).strip().lower()
        shape = shape if shape in _SHAPE_SET else None

        def _to_bool(v) -> Optional[bool]:
            if isinstance(v, bool):
                return v
            if isinstance(v, str):
                if v.lower() in ("true", "yes", "1"):
                    return True
                if v.lower() in ("false", "no", "0"):
                    return False
            return None

        has_blood = _to_bool(parsed.get("has_blood"))
        has_mucus = _to_bool(parsed.get("has_mucus"))
        advice = str(parsed.get("advice", "")).strip()
        conf = parsed.get("confidence")
        confidence = float(conf) if isinstance(conf, (int, float)) else 0.5
        confidence = max(0.0, min(1.0, confidence))
    except (TypeError, ValueError):
        return None

    return {
        "health_score": score,
        "color": color,
        "shape": shape,
        "has_blood": has_blood,
        "has_mucus": has_mucus,
        "advice": advice,
        "confidence": round(confidence, 3),
    }


def judge(image_path: str, features: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    meta: Dict[str, Any] = {"used": False, "model": _MODEL, "api_base": _API_BASE}
    if not _API_KEY:
        meta["reason"] = "no_api_key"
        return None, meta
    encoded = _encode_image(image_path)
    if not encoded:
        meta["reason"] = "encode_failed"
        return None, meta
    b64, mime = encoded
    try:
        from openai import OpenAI  # type: ignore
    except Exception as e:  # noqa: BLE001
        meta["reason"] = f"import_openai_failed: {type(e).__name__}: {e}"
        return None, meta

    try:
        client = OpenAI(api_key=_API_KEY, base_url=_API_BASE or None, timeout=_TIMEOUT)
        features_text = json.dumps(features, ensure_ascii=False)[:4000]
        content = [
            {"type": "text", "text": _PROMPT.format(features_json=features_text)},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]
        t0 = time.time()
        resp = client.chat.completions.create(
            model=_MODEL,
            messages=[{"role": "user", "content": content}],
            temperature=0.1,
            max_tokens=600,
        )
        meta["latency_ms"] = int((time.time() - t0) * 1000)
        text = resp.choices[0].message.content or ""
    except Exception as e:  # noqa: BLE001
        meta["reason"] = f"api_error: {type(e).__name__}: {str(e)[:300]}"
        return None, meta

    parsed = _parse_json(text)
    if not parsed:
        meta["reason"] = "parse_failed"
        meta["raw"] = text[:500]
        return None, meta
    cleaned = _validate(parsed)
    if not cleaned:
        meta["reason"] = "validate_failed"
        meta["raw"] = text[:500]
        return None, meta
    meta["used"] = True
    return cleaned, meta


def get_vlm_config() -> Dict[str, Any]:
    """暴露 VLM 连接配置，供纯文本对话 agent 复用同一套密钥与模型。"""
    return {
        "api_key": _API_KEY,
        "base_url": _API_BASE,
        "model": _MODEL,
        "timeout": _TIMEOUT,
    }
