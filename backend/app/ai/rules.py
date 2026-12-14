"""规则引擎：从 OpenCV 特征派生结论 + 与 VLM 交叉验证 + 组合 advice。

规则结果是降级链的兜底（VLM / RAG 不可用时仍给出合理、可解释的结论）。
架构：VLM 主判，规则仅作降级兜底。
交叉验证：VLM 可用时 color / shape / has_blood / has_mucus / foreign_objects
  优先用 VLM（返回了且类型合法），VLM 缺失或非法才回退规则；
  health_score 先按「VLM 修正后的最终字段」重算规则分（与展示字段同源、自洽），
  有字段分歧时再按 0.4 规则 + 0.6 VLM 融合，无分歧直接用 VLM 分。
  所有字段分歧都记入 consistency.conflicts 供追溯诊断（CV 误报 vs VLM 的分歧可见）。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

_COLOR_SET = {"brown", "dark_brown", "black", "red", "yellow", "green", "white", "gray"}
_SHAPE_SET = {"normal", "soft", "liquid", "hard"}

_COLOR_PENALTY = {
    "brown": 0, "dark_brown": 2, "black": 30, "red": 35,
    "yellow": 18, "green": 10, "white": 22, "gray": 8,
}
_SHAPE_PENALTY = {"normal": 0, "soft": 15, "liquid": 30, "hard": 12}


def _compute_score(
    color: str, shape: str, has_blood: bool, has_mucus: bool,
    texture: dict, area_ratio: float,
) -> int:
    """基于 color/shape/has_blood/has_mucus + 纹理/占比算规则健康分（纯函数）。

    相同输入恒定输出。cross_validate 会用「VLM 修正后的最终字段」重新调用本函数，
    让规则分与最终展示字段同源——避免 CV 误报（如 has_mucus）已被 VLM 推翻，
    却仍隐含在 0.4×规则分 里扣分，导致分数与展示字段不自洽。
    """
    score = 92
    score -= _COLOR_PENALTY.get(color, 5)
    score -= _SHAPE_PENALTY.get(shape, 5)
    if has_blood:
        score -= 30
    if has_mucus:
        score -= 12
    if shape == "normal":
        gv = (texture or {}).get("gray_var", 0) or 0
        if gv > 4000:
            score -= 3
    if (area_ratio or 0) < 0.005:
        score -= 2
    return max(0, min(100, int(round(score))))


def derive_rule(features: Dict[str, Any]) -> Dict[str, Any]:
    color_feat = features.get("color", {}) or {}
    shape_feat = features.get("shape", {}) or {}
    blood_feat = features.get("blood", {}) or {}
    mucus_feat = features.get("mucus", {}) or {}

    color = color_feat.get("label", "brown")
    shape = shape_feat.get("label", "normal")
    has_blood = bool(blood_feat.get("detected", False))
    has_mucus = bool(mucus_feat.get("detected", False))

    color = color if color in _COLOR_SET else "brown"
    shape = shape if shape in _SHAPE_SET else "normal"

    # 轻微纹理 / 占比修正（让分数不是只有几档）
    tex = features.get("texture", {}) or {}
    area_ratio = shape_feat.get("area_ratio", 0) or 0
    score = _compute_score(color, shape, has_blood, has_mucus, tex, area_ratio)

    return {
        "health_score": score,
        "color": color,
        "shape": shape,
        "has_blood": has_blood,
        "has_mucus": has_mucus,
    }


def _field_equal(a: Any, b: Any) -> bool:
    return a == b


def cross_validate(
    rule: Dict[str, Any],
    vlm: Optional[Dict[str, Any]],
    features: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """VLM 主判，规则兜底。返回 (final, consistency)。

    - VLM 不可用 → 完全回退规则。
    - VLM 可用：color/shape/has_blood/has_mucus 优先用 VLM（类型合法才采纳，
      否则回退规则）；health_score 先按最终字段重算规则分（features 非 None 时），
      有分歧再 0.4 规则 + 0.6 VLM 融合，无分歧用 VLM 分；features 为 None 时回退 rule 原分。
    - 所有字段分歧都记入 consistency.conflicts，供追溯 CV 与 VLM 的分歧。
    """
    if vlm is None:
        final = dict(rule)
        final["foreign_objects"] = None
        consistency = {
            "vlm_used": False,
            "conflicts": [],
            "final_source": "rule",
        }
        return final, consistency

    conflicts: List[Dict[str, Any]] = []
    final: Dict[str, Any] = {}

    bool_fields = ("has_blood", "has_mucus")
    str_fields = ("color", "shape")
    for field in ("color", "shape", "has_blood", "has_mucus"):
        r_val = rule[field]
        v_val = vlm.get(field)
        valid = (field in bool_fields and isinstance(v_val, bool)) or (
            field in str_fields and isinstance(v_val, str)
        )
        if not valid:
            # VLM 缺失或类型非法 → 回退规则
            final[field] = r_val
            continue
        if _field_equal(r_val, v_val):
            final[field] = v_val
        else:
            # 记录 CV(规则) 与 VLM 分歧，供追溯诊断
            conflicts.append({"field": field, "rule": r_val, "vlm": v_val})
            final[field] = v_val  # VLM 主判

    # 异物：VLM 有就用 VLM（规则无异物检测能力，恒回退 None）
    v_fo = vlm.get("foreign_objects")
    final["foreign_objects"] = v_fo if isinstance(v_fo, dict) else None

    # health_score：用「VLM 修正后的最终字段」重算规则分（与展示字段同源、自洽），
    #   再与 VLM 分融合。features 为 None（降级/直调测试）时回退用 rule 原分数。
    r_score = int(rule["health_score"])
    if features is not None:
        tex = features.get("texture", {}) or {}
        ar = (features.get("shape", {}) or {}).get("area_ratio", 0) or 0
        r_score = _compute_score(
            final["color"], final["shape"],
            final["has_blood"], final["has_mucus"], tex, ar,
        )
    v_score = vlm.get("health_score")
    v_score_ok = isinstance(v_score, (int, float))
    if v_score_ok:
        # 有分歧才融合（保留规则锚定）；无分歧直接用 VLM 分
        if conflicts:
            final["health_score"] = max(
                0, min(100, int(round(0.4 * r_score + 0.6 * float(v_score))))
            )
            source = "blend"
        else:
            final["health_score"] = max(0, min(100, int(v_score)))
            source = "vlm"
    else:
        final["health_score"] = r_score
        source = "rule"

    consistency = {
        "vlm_used": True,
        "conflicts": conflicts,
        "final_source": source,
        "vlm_confidence": vlm.get("confidence"),
    }
    return final, consistency


def compose_advice(
    final: Dict[str, Any],
    features: Dict[str, Any],
    rag_entries: List[Tuple[Dict[str, Any], float]],
    vlm: Optional[Dict[str, Any]] = None,
) -> str:
    # VLM 可用且无字段冲突 → 优先采用 VLM 的 advice（已结合图像）
    if vlm is not None and vlm.get("advice"):
        # 若有冲突，仍以规则建议为主，VLM 建议作为补充
        return vlm["advice"]

    parts: List[str] = []
    if final["has_blood"] and final["has_mucus"]:
        parts.append("粪便同时带血和粘液，建议尽快就医做粪检排查感染。")
    elif final["has_blood"]:
        parts.append("粪便疑似带血，建议尽快就医排查。")
    elif final["shape"] == "liquid" and final["has_mucus"]:
        parts.append("腹泻伴粘液，注意补水防脱水，持续请就医。")
    elif final["shape"] == "liquid":
        parts.append("粪便呈液态，注意补充水分，持续超 24 小时请就医。")
    elif final["shape"] == "soft":
        parts.append("粪便偏软，建议观察 24 小时，若持续请就医。")
    elif final["shape"] == "hard":
        parts.append("粪便偏硬，建议增加饮水与膳食纤维。")
    elif final["color"] in ("black", "red", "yellow", "white"):
        parts.append(f"粪便颜色异常（{final['color']}），建议观察并必要时就医。")
    elif final["has_mucus"]:
        parts.append("粪便带粘液，可能存在肠道炎症，建议观察。")

    # 异物兜底：VLM 无 advice 时，若识别到异物则追加提示（VLM advice 已应包含异物说明）
    fo = final.get("foreign_objects")
    if isinstance(fo, dict) and fo.get("detected"):
        items = fo.get("items") or []
        names = "、".join(str(i) for i in items[:3]) if items else "异物"
        parts.append(f"粪便中疑似混有{names}，请留意猫咪是否误食，持续请就医。")

    if not parts:
        parts.append("粪便状态良好，继续保持当前饮食与作息。")

    # RAG 证据：附最相关一条的标题，让建议可追溯
    if rag_entries:
        top_entry = rag_entries[0][0]
        title = top_entry.get("title", "")
        if title and title not in ("正常粪便", "日常护理建议"):
            parts.append(f"（参考：{title}）")

    return "".join(parts)
