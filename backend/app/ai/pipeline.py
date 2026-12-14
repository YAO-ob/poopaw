"""AI 分析主管线。

流程：
    读图（失败抛异常 → 上层置 failed）
    → YOLO 检测定位 ROI（可选，失败降级整图）
    → OpenCV 提取颜色 / 形状 / 纹理 / 血迹 / 粘液特征
    → 规则派生结论（兜底）
    → RAG 检索相关健康知识（给 advice 提供依据）
    → VLM 多模态直判（可选，失败降级）
    → 规则 × VLM 交叉验证 → 最终结论
    → 组合 advice + 组装 raw_features

保证：任意阶段失败都降级，最终由规则兜底，接口不崩；
      仅在图片无法读取 / 解码时抛异常。
"""
from __future__ import annotations

import copy
import time
from typing import Any, Dict, List, Optional, Tuple

from . import detector, features, rag, rules, vlm


def _build_query(rule: Dict[str, Any], feat: Dict[str, Any]) -> str:
    terms: List[str] = [rule["color"], rule["shape"]]
    if rule["has_blood"]:
        terms.extend(["带血", "血液"])
    if rule["has_mucus"]:
        terms.extend(["粘液", "肠粘膜"])
    if rule["shape"] == "liquid":
        terms.append("腹泻")
    if rule["shape"] == "hard":
        terms.append("便秘")
    if rule["color"] in ("black", "red", "yellow", "white", "green"):
        terms.append("颜色异常")
    return " ".join(terms)


def _degraded_result(reason: str) -> Dict[str, Any]:
    """头部合法但解码失败时的降级结果：保持 completed，不崩、有明确提示。"""
    return {
        "health_score": 50,
        "has_blood": False,
        "has_mucus": False,
        "color": "brown",
        "shape": "normal",
        "foreign_objects": None,
        "advice": "图像无法解析，请重新拍摄上传。",
        "raw_features": {
            "pipeline": {
                "degraded": True,
                "reason": reason,
                "features_ok": False,
                "latency_ms": 0,
            }
        },
    }


def run(image_path: str) -> Dict[str, Any]:
    t0 = time.time()
    # 1. 读图 —— 路径/空文件/非图片抛异常 → 上层置 failed；
    #    头部合法但解码失败返回 None → 降级 completed（不崩）。
    img = features.read_image(image_path)
    if img is None:
        return _degraded_result("image_decode_failed")

    pipeline_meta: Dict[str, Any] = {}

    # 2. YOLO 检测（可选）→ 取最高置信检测框作为 ROI
    dets, det_meta = detector.detect(img)
    pipeline_meta["detector"] = det_meta
    bbox: Optional[List[int]] = None
    best = det_meta.get("best")
    if isinstance(best, dict):
        bbox = best.get("bbox")

    # 3. OpenCV 特征（始终执行，降级链核心）
    feat = features.extract_features(img, bbox=bbox)
    pipeline_meta["features_ok"] = True

    # 4. 规则结论（兜底）
    rule = rules.derive_rule(feat)
    pipeline_meta["rule"] = rule

    # 5. RAG 检索
    query = _build_query(rule, feat)
    rag_entries: List[Tuple[Dict[str, Any], float]] = rag.retrieve(query, top_k=3)
    pipeline_meta["rag"] = {
        "query": query,
        "hits": [
            {"id": e.get("id"), "title": e.get("title"), "score": round(s, 4)}
            for e, s in rag_entries
        ],
    }

    # 6. VLM 直判（可选）—— 过滤掉 CV 的 blood / mucus 判定子对象，
    #    避免豆腐砂白颗粒 / 反光等 CV 系统性误报带偏 VLM 的独立判断。
    #    原始完整 feat 仍存入 raw_features.features 供追溯 CV 误报。
    feat_for_vlm = copy.deepcopy(feat)
    feat_for_vlm.pop("mucus", None)
    feat_for_vlm.pop("blood", None)
    vlm_res, vlm_meta = vlm.judge(image_path, feat_for_vlm)
    pipeline_meta["vlm"] = vlm_meta
    pipeline_meta["vlm_feat_keys"] = sorted(feat_for_vlm.keys())

    # 7. 交叉验证 → 最终结论（传入原始 feat，让规则分按 VLM 修正后的最终字段重算）
    final, consistency = rules.cross_validate(rule, vlm_res, feat)
    pipeline_meta["consistency"] = consistency

    # 8. advice
    advice = rules.compose_advice(final, feat, rag_entries, vlm_res)

    # 9. 组装可追溯的 raw_features
    degraded = bool(
        (not det_meta.get("available")) or (not vlm_meta.get("used"))
    )
    pipeline_meta["latency_ms"] = int((time.time() - t0) * 1000)
    pipeline_meta["degraded"] = degraded

    raw_features: Dict[str, Any] = {
        "detector": det_meta,
        "detections": dets,
        "features": feat,
        "rag": pipeline_meta["rag"],
        "vlm": vlm_meta,
        "consistency": consistency,
        "pipeline": pipeline_meta,
    }

    return {
        "health_score": final["health_score"],
        "has_blood": final["has_blood"],
        "has_mucus": final["has_mucus"],
        "color": final["color"],
        "shape": final["shape"],
        "foreign_objects": final.get("foreign_objects"),
        "advice": advice,
        "raw_features": raw_features,
    }
