"""VLM 单元测试（不联网）：锁定 max_tokens 策略，防止推理模型预算被截断回归。"""
from app.ai import vlm


def test_max_tokens_reasoning_models_get_larger_budget():
    # deepseek-flash / reasoner / r1 等推理模型会先生成 reasoning_content，
    # 与 content 共用预算，需给足余量避免 content 被截断为 null
    assert vlm._max_tokens_for("deepseek-flash") == 4000
    assert vlm._max_tokens_for("deepseek-v4-flash") == 4000
    assert vlm._max_tokens_for("deepseek-reasoner") == 4000
    assert vlm._max_tokens_for("deepseek-r1") == 4000
    assert vlm._max_tokens_for("DEEPSEEK-FLASH") == 4000  # 大小写不敏感


def test_max_tokens_non_reasoning_models_stay_small():
    assert vlm._max_tokens_for("gpt-4o") == 1000
    assert vlm._max_tokens_for("qwen-vl-plus") == 1000
    assert vlm._max_tokens_for("glm-4v") == 1000
    assert vlm._max_tokens_for("") == 1000


# ---------- foreign_objects 校验 ----------
def _base_parsed(**overrides):
    p = {
        "health_score": 80, "color": "brown", "shape": "normal",
        "has_blood": False, "has_mucus": False,
        "advice": "状态良好", "confidence": 0.8,
    }
    p.update(overrides)
    return p


def test_validate_foreign_objects_valid():
    parsed = _base_parsed(foreign_objects={"detected": True, "items": ["线绳"], "confidence": 0.7})
    cleaned = vlm._validate(parsed)
    assert cleaned["foreign_objects"] == {"detected": True, "items": ["线绳"], "confidence": 0.7}


def test_validate_foreign_objects_absent_is_none():
    assert vlm._validate(_base_parsed())["foreign_objects"] is None


def test_validate_foreign_objects_detected_not_bool_is_none():
    parsed = _base_parsed(foreign_objects={"detected": "yes", "items": []})
    cleaned = vlm._validate(parsed)
    assert cleaned is not None  # 整体仍成功，不被异物字段拖垮
    assert cleaned["foreign_objects"] is None


def test_validate_foreign_objects_items_not_list_is_none():
    parsed = _base_parsed(foreign_objects={"detected": True, "items": "线绳"})
    assert vlm._validate(parsed)["foreign_objects"] is None


def test_validate_foreign_objects_confidence_default_and_clamp():
    parsed = _base_parsed(foreign_objects={"detected": False, "items": []})
    assert vlm._validate(parsed)["foreign_objects"]["confidence"] == 0.5
    parsed2 = _base_parsed(foreign_objects={"detected": False, "items": [], "confidence": 1.5})
    assert vlm._validate(parsed2)["foreign_objects"]["confidence"] == 1.0


def test_validate_foreign_objects_filters_non_string_items():
    parsed = _base_parsed(foreign_objects={"detected": True, "items": ["线绳", 123, "", None, " 塑料 "]})
    assert vlm._validate(parsed)["foreign_objects"]["items"] == ["线绳", "塑料"]


def test_validate_foreign_objects_does_not_fail_whole_validate():
    parsed = _base_parsed(health_score=92, foreign_objects={"detected": 123})
    cleaned = vlm._validate(parsed)
    assert cleaned is not None
    assert cleaned["health_score"] == 92
    assert cleaned["foreign_objects"] is None
