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
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

_TIMEOUT = float(os.getenv("VLM_TIMEOUT", "20"))
_API_BASE = os.getenv("VLM_API_BASE", "https://api.openai.com/v1").strip()
_API_KEY = os.getenv("VLM_API_KEY", "").strip()
_MODEL = os.getenv("VLM_MODEL", "gpt-4o").strip()

# 运行时配置文件：前端保存的 VLM 配置，优先级高于环境变量；缺字段时自动忽略
_RUNTIME_CONFIG_PATH = Path(__file__).resolve().parents[2] / "vlm_runtime.json"

_COLOR_SET = {"brown", "dark_brown", "black", "red", "yellow", "green", "white", "gray"}
_SHAPE_SET = {"normal", "soft", "liquid", "hard"}


def _load_runtime_config() -> Dict[str, Any]:
    """读取前端保存的运行时 VLM 配置；文件缺失/损坏/非 dict 时返回 {}。"""
    try:
        with open(_RUNTIME_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_runtime_config(data: Dict[str, Any]) -> None:
    """覆盖写运行时配置文件（只存允许的字段）。"""
    payload = {
        k: data[k]
        for k in ("api_base", "api_key", "model")
        if k in data and isinstance(data[k], str)
    }
    _RUNTIME_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_RUNTIME_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def mask_key(s: Optional[str]) -> Optional[str]:
    """API Key 脱敏：>=8 位返回前4+***+后4，不足 8 位全打码；空值返回 None。"""
    if not s:
        return None
    if len(s) >= 8:
        return f"{s[:4]}***{s[-4:]}"
    return "*" * len(s)


_PROMPT = """你是一个兽医辅助 AI，正在分析猫砂盆中猫粪便的照片。

以下是计算机视觉（CV）自动提取的客观数值特征（JSON）。注意：这些特征仅作参考，
猫砂类型、光照、反光都会让 CV 数值产生误报，请你以自己看到的图像内容为准独立判断，
不要盲从下方的 CV 数值。输入特征中不包含「是否带血 / 是否带粘液」的 CV 判定，请你完全依据图像自行判断：
{features_json}

猫砂类型参考（这些是猫砂，不是粘液 / 血液，不要误判）：
- 豆腐砂：白色 / 浅黄色柱状或颗粒，吸水后易碎
- 膨润土：灰色 / 棕色细砂，遇尿结团
- 水晶砂：蓝色 / 透明硅胶颗粒，表面有反光
- 混合砂：上述两种或以上混合
- 纸砂：浅黄色 / 灰色纸粒

请结合图片内容判断猫粪便健康状况，并识别粪便中是否混有异物（如塑料、线绳、毛发团、
骨头、布条、虫体等，可能提示猫咪误食）。

只输出一个 JSON 对象，不要输出 Markdown 代码块或任何解释文字，字段如下：
- health_score: 整数，0-100，越高越健康
- color: 字符串，取值 brown/dark_brown/black/red/yellow/green/white/gray
- shape: 字符串，取值 normal/soft/liquid/hard
- has_blood: 布尔值，粪便是否带血
- has_mucus: 布尔值，粪便是否带粘液（注意区分猫砂本身的白色 / 反光）
- foreign_objects: 对象 {{"detected": 布尔值是否识别到异物, "items": 字符串数组（中文短语，无异物返回空数组 []）, "confidence": 浮点数 0-1}}
- advice: 字符串，基于证据的简短中文建议（不超过 60 字，若有异物请在建议中提及）
- confidence: 浮点数，0-1，你对本次整体判断的置信度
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


def _validate_foreign_objects(parsed: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """校验 VLM 输出的 foreign_objects。合法返回规整后的 dict，非法返回 None（不影响整体结论）。"""
    fo = parsed.get("foreign_objects")
    if not isinstance(fo, dict):
        return None
    detected = fo.get("detected")
    if not isinstance(detected, bool):
        return None
    items = fo.get("items", [])
    if not isinstance(items, list):
        return None
    clean_items = [str(x).strip() for x in items if isinstance(x, str) and str(x).strip()]
    conf = fo.get("confidence")
    confidence = float(conf) if isinstance(conf, (int, float)) else 0.5
    confidence = max(0.0, min(1.0, confidence))
    return {
        "detected": detected,
        "items": clean_items,
        "confidence": round(confidence, 3),
    }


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
        "foreign_objects": _validate_foreign_objects(parsed),
        "advice": advice,
        "confidence": round(confidence, 3),
    }


def _max_tokens_for(model: str) -> int:
    """按模型选择 max_tokens 预算。

    deepseek-flash / deepseek-reasoner 等推理模型会先生成 reasoning_content（思维链），
    它与最终 content 共用 max_tokens 预算；预算太小会导致思考把额度耗光、content 为空
    （finish_reason="length"），进而 parse_failed、VLM 结论被丢弃。给推理模型更大余量。
    """
    name = (model or "").lower()
    if "flash" in name or "reasoner" in name or "r1" in name:
        return 4000
    return 1000


def judge(image_path: str, features: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    cfg = get_vlm_config()
    api_key = cfg["api_key"]
    api_base = cfg["base_url"]
    model = cfg["model"]
    meta: Dict[str, Any] = {"used": False, "model": model, "api_base": api_base}
    if not api_key:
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
        client = OpenAI(api_key=api_key, base_url=api_base or None, timeout=_TIMEOUT)
        features_text = json.dumps(features, ensure_ascii=False)[:4000]
        content = [
            {"type": "text", "text": _PROMPT.format(features_json=features_text)},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]
        t0 = time.time()
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": content}],
            temperature=0.1,
            max_tokens=_max_tokens_for(model),
        )
        meta["latency_ms"] = int((time.time() - t0) * 1000)
        choice = resp.choices[0]
        msg = choice.message
        # 诊断字段：content 为空时可立刻区分是 length 截断（推理模型思考耗光预算）
        # 还是别的原因；无论后续 parse 是否成功都记录。
        meta["finish_reason"] = getattr(choice, "finish_reason", None)
        reasoning = getattr(msg, "reasoning_content", None)
        if not reasoning:
            extra = getattr(msg, "model_extra", None) or {}
            if isinstance(extra, dict):
                reasoning = extra.get("reasoning_content")
        meta["has_reasoning"] = bool(reasoning)
        text = msg.content or ""
    except Exception as e:  # noqa: BLE001
        meta["reason"] = f"api_error: {type(e).__name__}: {str(e)[:300]}"
        return None, meta

    parsed = _parse_json(text)
    if parsed:
        # 存 VLM 原始解析 JSON（限 500 字），供追溯 validate_failed / 结论分歧
        meta["raw_parsed"] = json.dumps(parsed, ensure_ascii=False)[:500]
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
    """暴露 VLM 连接配置：运行时配置（前端保存）覆盖环境变量，环境变量作 fallback。

    source: "runtime"（运行时配置了 key）| "env"（仅环境变量有 key）| "none"（都没有）。
    每次调用都重读 vlm_runtime.json，因此前端保存后下次调用立即生效，无需重启。
    """
    runtime = _load_runtime_config()
    rt_key = (runtime.get("api_key") or "").strip()
    rt_base = (runtime.get("api_base") or "").strip()
    rt_model = (runtime.get("model") or "").strip()

    api_key = rt_key or _API_KEY
    base_url = rt_base or _API_BASE
    model = rt_model or _MODEL

    if rt_key:
        source = "runtime"
    elif _API_KEY:
        source = "env"
    else:
        source = "none"

    return {
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
        "timeout": _TIMEOUT,
        "source": source,
    }
