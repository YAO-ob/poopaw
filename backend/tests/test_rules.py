"""规则引擎单测（纯函数，不联网）：VLM 主判架构反转后的 cross_validate 与 compose_advice。"""
from app.ai import rules


def _rule(**over):
    r = {
        "health_score": 80,
        "color": "brown",
        "shape": "normal",
        "has_blood": False,
        "has_mucus": False,
    }
    r.update(over)
    return r


def _vlm(**over):
    v = {
        "health_score": 80,
        "color": "brown",
        "shape": "normal",
        "has_blood": False,
        "has_mucus": False,
        "foreign_objects": {"detected": False, "items": [], "confidence": 0.9},
        "confidence": 0.9,
    }
    v.update(over)
    return v


# ---------- VLM 不可用 → 完全回退规则 ----------
def test_cross_validate_vlm_none_falls_back_to_rule():
    rule = _rule(has_mucus=True, health_score=55)
    final, cons = rules.cross_validate(rule, None)
    assert final["has_mucus"] is True
    assert final["health_score"] == 55
    assert final["foreign_objects"] is None
    assert cons["vlm_used"] is False
    assert cons["final_source"] == "rule"
    assert cons["conflicts"] == []


# ---------- 核心：VLM 推翻 CV 的 has_mucus 误报 ----------
def test_cross_validate_vlm_overrides_cv_mucus_false_positive():
    # CV 把豆腐砂白颗粒误判为 mucus=True，VLM 看图判 False
    rule = _rule(has_mucus=True, health_score=60)
    vlm = _vlm(has_mucus=False, health_score=88)
    final, cons = rules.cross_validate(rule, vlm)
    assert final["has_mucus"] is False  # VLM 主判，不再被 CV 带偏
    # has_mucus 分歧被记录
    assert any(c["field"] == "has_mucus" and c["rule"] is True and c["vlm"] is False
               for c in cons["conflicts"])
    # 有冲突 → score 按 0.4 规则 + 0.6 VLM 融合：0.4*60 + 0.6*88 = 76.8 → 77
    assert final["health_score"] == 77
    assert cons["final_source"] == "blend"


# ---------- 无冲突 → 直接用 VLM ----------
def test_cross_validate_no_conflict_uses_vlm_score():
    rule = _rule(health_score=80)
    vlm = _vlm(health_score=85)
    final, cons = rules.cross_validate(rule, vlm)
    assert final["health_score"] == 85
    assert cons["final_source"] == "vlm"
    assert cons["conflicts"] == []


# ---------- VLM 字段类型非法 → 回退规则 ----------
def test_cross_validate_invalid_vlm_types_fall_back():
    rule = _rule(color="brown", shape="normal", has_mucus=True, health_score=80)
    vlm = _vlm(color="red", shape=123, has_mucus="yes", health_score=90)
    final, cons = rules.cross_validate(rule, vlm)
    assert final["color"] == "red"        # 合法 str → VLM 赢
    assert final["shape"] == "normal"     # 非 str → 回退规则
    assert final["has_mucus"] is True     # 非 bool → 回退规则
    assert any(c["field"] == "color" for c in cons["conflicts"])


# ---------- health_score 融合公式 ----------
def test_cross_validate_score_blend_weights():
    rule = _rule(has_mucus=True, health_score=60)   # 制造冲突
    vlm = _vlm(has_mucus=False, health_score=90)
    final, _ = rules.cross_validate(rule, vlm)
    # 0.4 * 60 + 0.6 * 90 = 78
    assert final["health_score"] == 78


# ---------- foreign_objects 透传 / 非法置 None ----------
def test_cross_validate_foreign_objects_passthrough():
    fo = {"detected": True, "items": ["线绳", "塑料"], "confidence": 0.8}
    vlm = _vlm(foreign_objects=fo)
    final, _ = rules.cross_validate(_rule(), vlm)
    assert final["foreign_objects"] == fo

    vlm_bad = _vlm(foreign_objects="not-a-dict")
    final2, _ = rules.cross_validate(_rule(), vlm_bad)
    assert final2["foreign_objects"] is None


# ---------- compose_advice：VLM advice 优先 ----------
def test_compose_advice_prefers_vlm_advice():
    final = _rule()
    advice = rules.compose_advice(final, {}, [], {"advice": "VLM 的建议"})
    assert advice == "VLM 的建议"


# ---------- compose_advice：无 VLM advice 时异物兜底 ----------
def test_compose_advice_foreign_object_fallback():
    final = {
        "has_blood": False, "has_mucus": False,
        "color": "brown", "shape": "normal",
        "foreign_objects": {"detected": True, "items": ["塑料", "线绳"]},
    }
    advice = rules.compose_advice(final, {}, [], None)
    assert "塑料" in advice
    assert "误食" in advice


# ---------- compose_advice：无异常无异物 → 正常结论 ----------
def test_compose_advice_normal():
    final = {"has_blood": False, "has_mucus": False, "color": "brown", "shape": "normal"}
    advice = rules.compose_advice(final, {}, [], None)
    assert "良好" in advice


# ---------- 关键自测：derive_rule 抽 _compute_score 后行为不变 ----------
def _feat_mucus_false_positive():
    return {
        "color": {"label": "brown"},
        "shape": {"label": "normal", "area_ratio": 0.1},
        "texture": {"gray_var": 1000},
        "mucus": {"detected": True},
        "blood": {"detected": False},
    }


def test_derive_rule_behavior_unchanged_after_refactor():
    features = _feat_mucus_false_positive()
    rule = rules.derive_rule(features)
    # 抽函数后 derive_rule 必须与直接调 _compute_score（同一组最终字段）完全一致
    assert rule["health_score"] == rules._compute_score(
        rule["color"], rule["shape"], rule["has_blood"], rule["has_mucus"],
        features.get("texture", {}), (features.get("shape", {}) or {}).get("area_ratio", 0),
    )
    # 已知值锁定：brown + normal + 无血 + 有黏液（扣 12）→ 92 - 12 = 80
    assert rule["health_score"] == 80
    assert rule["has_mucus"] is True


# ---------- 新逻辑：规则分按 VLM 修正后的最终字段重算（与展示字段同源自洽）----------
def test_cross_validate_score_recomputed_from_final_fields():
    """CV 误报 has_mucus=True（扣 12 分），VLM 推翻为 False → 自洽规则分不再扣黏液分，融合分更高。"""
    features = _feat_mucus_false_positive()
    rule = rules.derive_rule(features)
    assert rule["has_mucus"] is True
    assert rule["health_score"] == 80  # 含黏液扣分：92 - 12

    vlm = _vlm(has_mucus=False, health_score=88)
    final, cons = rules.cross_validate(rule, vlm, features)
    assert final["has_mucus"] is False  # 展示字段：VLM 推翻 CV 误报
    assert any(c["field"] == "has_mucus" for c in cons["conflicts"])
    # 自洽规则分按最终字段（has_mucus=False）重算 = 92；融合 0.4*92 + 0.6*88 = 89.6 → 90
    assert final["health_score"] == 90
    assert cons["final_source"] == "blend"

    # 对比：features=None 时回退用 rule 原分（仍含黏液扣分）→ 融合分更低
    final_old, _ = rules.cross_validate(rule, vlm)  # features 默认 None
    assert final_old["health_score"] == 85  # 0.4*80 + 0.6*88 = 84.8 → 85
    assert final["health_score"] > final_old["health_score"]  # 自洽分更高


# ---------- features=None 回退用 rule 原分数（不崩，行为与改前一致）----------
def test_cross_validate_features_none_falls_back_to_rule_score():
    rule = _rule(has_mucus=True, health_score=60)
    vlm = _vlm(has_mucus=False, health_score=88)
    final, _ = rules.cross_validate(rule, vlm)  # 不传 features
    # 回退 rule 原分 60：0.4*60 + 0.6*88 = 76.8 → 77
    assert final["health_score"] == 77
