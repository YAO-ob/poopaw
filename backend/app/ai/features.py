"""OpenCV 特征提取：颜色 / 形状 / 纹理 / 血迹 / 粘液。

纯 numpy + opencv，无模型依赖，始终可用（降级链最后一环）。
所有输出均为 JSON 可序列化的原生 Python 类型（无 numpy 标量 / 数组）。
"""
from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np


def _has_image_magic(data: bytes) -> bool:
    """校验是否为受支持的图片格式（PNG / JPEG / WebP）头部。"""
    if data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff"):
        return True
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


# ---------- 读图 ----------
def read_image(image_path: str) -> Optional[np.ndarray]:
    """稳健读图（兼容 Windows 中文路径）。

    抛异常（上层置 failed）的情形：
      - 路径不存在 / 不是文件 → FileNotFoundError
      - 文件为空 → ValueError
      - 没有合法图片头部（非图片文件） → ValueError
    返回 None（上层降级为 completed，不崩）的情形：
      - 头部合法但像素数据损坏 / 解码失败（如测试用占位 PNG）
    """
    p = Path(image_path)
    if not p.exists() or not p.is_file():
        raise FileNotFoundError(f"image not found: {image_path}")
    data = p.read_bytes()
    if not data:
        raise ValueError("image file is empty")
    if not _has_image_magic(data):
        raise ValueError(f"not a supported image (no valid magic): {image_path}")

    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is not None and img.size > 0:
        return img

    # Pillow 兜底：兼容 OpenCV 严格校验拒绝但头部合法的图像
    try:
        from PIL import Image  # type: ignore

        with Image.open(io.BytesIO(data)) as pim:
            pim.load()
            rgb = np.array(pim.convert("RGB"))
        if rgb.size > 0:
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:  # noqa: BLE001
        pass
    return None


# ---------- 颜色 ----------
def _region(mask: Optional[np.ndarray], shape_h: int, shape_w: int) -> Optional[np.ndarray]:
    """返回布尔区域掩膜；mask 为空/无效时返回 None（表示全区域）。"""
    if mask is not None and mask.size and mask.any():
        return mask > 0
    return None


def _color_ratios(hsv: np.ndarray, mask: Optional[np.ndarray] = None) -> Dict[str, float]:
    """统计各颜色区间像素占区域（默认主体掩膜，无则全 ROI）的比例。"""
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    region = _region(mask, h.shape[0], h.shape[1])
    total = float(region.sum()) if region is not None else float(h.size)
    if total == 0:
        return {k: 0.0 for k in
                ["black", "white", "gray", "red", "orange", "yellow", "green", "brown"]}
    red_mask = ((h <= 10) | (h >= 170)) & (s >= 60) & (v >= 50)
    orange_mask = (h >= 8) & (h <= 18) & (s >= 50) & (v >= 60)
    yellow_mask = (h >= 18) & (h <= 38) & (s >= 50) & (v >= 100)
    green_mask = (h >= 39) & (h <= 85) & (s >= 40) & (v >= 60)
    black_mask = v <= 50
    white_mask = (v >= 210) & (s <= 35)
    gray_mask = (v > 50) & (v < 210) & (s <= 35)
    brown_mask = (
        (s >= 35) & (v >= 35) & (v <= 160)
        & ~red_mask & ~orange_mask & ~yellow_mask & ~green_mask
    )

    def _ratio(m: np.ndarray) -> float:
        if region is not None:
            m = m & region
        return float(m.sum()) / total

    return {
        "black": _ratio(black_mask),
        "white": _ratio(white_mask),
        "gray": _ratio(gray_mask),
        "red": _ratio(red_mask),
        "orange": _ratio(orange_mask),
        "yellow": _ratio(yellow_mask),
        "green": _ratio(green_mask),
        "brown": _ratio(brown_mask),
    }


def classify_color(
    hsv: np.ndarray, mask: Optional[np.ndarray] = None
) -> Tuple[str, Dict[str, float]]:
    ratios = _color_ratios(hsv, mask)
    ranked = sorted(
        ((k, v) for k, v in ratios.items() if k not in ("gray", "white")),
        key=lambda x: x[1],
        reverse=True,
    )
    label = ranked[0][0] if ranked and ranked[0][1] > 0 else "brown"
    mapping = {
        "black": "black", "red": "red", "orange": "brown",
        "yellow": "yellow", "green": "green", "brown": "brown",
    }
    label = mapping.get(label, "brown")
    if label == "brown":
        region = _region(mask, hsv.shape[0], hsv.shape[1])
        v_chan = hsv[:, :, 2][region] if region is not None else hsv[:, :, 2]
        if v_chan.size:
            if float(v_chan.mean()) < 75:
                label = "dark_brown"
    return label, ratios


# ---------- 形状 / 纹理 ----------
def _segment_subject(bgr: np.ndarray) -> Tuple[Optional[np.ndarray], np.ndarray]:
    """分离主体（粪便）与背景，返回 (最大轮廓, 掩膜)。无轮廓时轮廓为 None。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    s = hsv[:, :, 1]
    v = hsv[:, :, 2]
    # 主体：有一定饱和度 或 偏暗（排除高亮近白背景）
    mask = ((s > 25) | (v < 200)).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None, mask
    cnt = max(contours, key=cv2.contourArea)
    return cnt, mask


def extract_shape_features(bgr: np.ndarray) -> Tuple[Dict[str, Any], Optional[np.ndarray]]:
    h, w = bgr.shape[:2]
    area_total = float(h * w)
    cnt, mask = _segment_subject(bgr)
    base = {
        "image_size": [int(w), int(h)],
        "area_ratio": 0.0,
        "aspect_ratio": 1.0,
        "solidity": 0.0,
        "extent": 0.0,
        "circularity": 0.0,
        "perimeter": 0.0,
        "bbox": [0, 0, int(w), int(h)],
    }
    if cnt is None:
        return base, mask
    c_area = float(cv2.contourArea(cnt))
    x, y, bw, bh = cv2.boundingRect(cnt)
    hull = cv2.convexHull(cnt)
    hull_area = float(cv2.contourArea(hull))
    peri = float(cv2.arcLength(cnt, True))
    rect_area = float(bw * bh)
    base.update(
        {
            "area_ratio": round(c_area / area_total, 6) if area_total > 0 else 0.0,
            "aspect_ratio": round(float(bw) / float(bh), 4) if bh > 0 else 1.0,
            "solidity": round(c_area / hull_area, 4) if hull_area > 0 else 0.0,
            "extent": round(c_area / rect_area, 4) if rect_area > 0 else 0.0,
            "circularity": round((4 * math.pi * c_area) / (peri * peri), 4) if peri > 0 else 0.0,
            "perimeter": round(peri, 2),
            "bbox": [int(x), int(y), int(bw), int(bh)],
        }
    )
    return base, mask


def classify_shape(feat: Dict[str, Any]) -> str:
    area_ratio = float(feat.get("area_ratio", 0.0))
    solidity = float(feat.get("solidity", 0.0))
    aspect = float(feat.get("aspect_ratio", 1.0))
    if area_ratio < 0.01:
        return "normal"
    if solidity < 0.55:
        return "liquid"
    if solidity < 0.72 or aspect > 2.8:
        return "soft"
    if solidity > 0.92 and (aspect > 2.5 or aspect < 0.5):
        return "hard"
    return "normal"


def extract_texture(bgr: np.ndarray) -> Dict[str, float]:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    lap = cv2.Laplacian(gray, cv2.CV_64F)
    return {
        "gray_mean": round(float(gray.mean()), 2),
        "gray_var": round(float(gray.var()), 2),
        "laplacian_var": round(float(lap.var()), 2),
    }


# ---------- 血迹 / 粘液 ----------
def detect_blood(hsv: np.ndarray, mask: Optional[np.ndarray] = None) -> Tuple[bool, float]:
    if hsv.size == 0:
        return False, 0.0
    h, s, v = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    red = (((h <= 10) | (h >= 170)) & (s >= 60) & (v >= 50))
    region = _region(mask, h.shape[0], h.shape[1])
    if region is not None:
        denom = float(region.sum())
        ratio = float((red & region).sum()) / denom if denom > 0 else 0.0
    else:
        ratio = float(red.sum()) / float(h.size)
    return bool(ratio > 0.005), round(ratio, 6)


def detect_mucus(hsv: np.ndarray, mask: Optional[np.ndarray]) -> Tuple[bool, float]:
    if hsv.size == 0:
        return False, 0.0
    # 粘液：主体区域内高亮、低饱和的光泽像素
    glossy = (hsv[:, :, 1] < 50) & (hsv[:, :, 2] > 170)
    if mask is not None and mask.size:
        region = mask > 0
        denom = float(region.sum())
        if denom == 0:
            return False, 0.0
        ratio = float((glossy & region).sum()) / denom
    else:
        ratio = float(glossy.sum()) / float(hsv[:, :, 0].size)
    return bool(ratio > 0.02), round(ratio, 6)


# ---------- 汇总 ----------
def extract_features(
    bgr: np.ndarray, bbox: Optional[List[int]] = None
) -> Dict[str, Any]:
    """提取 ROI（YOLO bbox 裁剪，缺省用整图）的全部视觉特征。"""
    h, w = bgr.shape[:2]
    roi_origin = (0, 0)
    if bbox is not None and len(bbox) == 4:
        x1, y1, x2, y2 = (max(0, int(v)) for v in bbox)
        x2, y2 = min(x2, w), min(y2, h)
        if x2 > x1 and y2 > y1:
            bgr = bgr[y1:y2, x1:x2]
            roi_origin = (x1, y1)

    if bgr.size == 0:
        bgr = np.zeros((1, 1, 3), dtype=np.uint8)

    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    # 先分割主体（粪便）掩膜：颜色 / 血迹 / 粘液 / 主色均值都在主体区域内统计，
    # 避免背景（猫砂）稀释特征，无 YOLO 时也能稳定工作。
    _, mask = _segment_subject(bgr)
    color_label, ratios = classify_color(hsv, mask)

    region = _region(mask, bgr.shape[0], bgr.shape[1])
    bgr_px = bgr[region] if region is not None else bgr.reshape(-1, 3)
    hsv_px = hsv[region] if region is not None else hsv.reshape(-1, 3)
    bgr_mean = bgr_px.mean(axis=0)
    hsv_mean = hsv_px.mean(axis=0)
    rgb_mean = [int(round(bgr_mean[2])), int(round(bgr_mean[1])), int(round(bgr_mean[0]))]

    shape_feat, _ = extract_shape_features(bgr)
    shape_label = classify_shape(shape_feat)
    tex = extract_texture(bgr)
    has_blood, blood_ratio = detect_blood(hsv, mask)
    has_mucus, mucus_ratio = detect_mucus(hsv, mask)

    ox, oy = roi_origin
    return {
        "image_size": [int(w), int(h)],
        "roi": {"x": int(ox), "y": int(oy), "w": int(bgr.shape[1]), "h": int(bgr.shape[0])},
        "color": {
            "label": color_label,
            "ratios": {k: round(v, 6) for k, v in ratios.items()},
            "rgb_mean": rgb_mean,
            "hsv_mean": [round(float(hsv_mean[0]), 2), round(float(hsv_mean[1]), 2),
                         round(float(hsv_mean[2]), 2)],
        },
        "shape": {
            "label": shape_label,
            "area_ratio": shape_feat["area_ratio"],
            "aspect_ratio": shape_feat["aspect_ratio"],
            "solidity": shape_feat["solidity"],
            "extent": shape_feat["extent"],
            "circularity": shape_feat["circularity"],
            "bbox": shape_feat["bbox"],
        },
        "texture": tex,
        "blood": {"detected": has_blood, "ratio": blood_ratio},
        "mucus": {"detected": has_mucus, "ratio": mucus_ratio},
    }
