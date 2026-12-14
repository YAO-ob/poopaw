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
