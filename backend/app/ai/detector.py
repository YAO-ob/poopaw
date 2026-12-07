"""YOLOv8 目标检测（可选增强）。

设计原则：
- 懒加载、单例，避免每次推理重复加载模型。
- 权重未在本地缓存时**不自动下载**（防止推理路径上阻塞事件循环 / 拖慢测试），
  直接降级为空检测，由下游用整图做特征提取。
- 任何导入 / 推理异常都捕获并记录到 meta，不向上抛，保证接口不崩。

启用方式：把权重放到本地后设置环境变量 AI_YOLO_WEIGHTS（默认 yolov8n.pt）。
首次获取权重：`python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"`
会下载到 Ultralytics 缓存目录，之后本模块即可自动发现。
"""
from __future__ import annotations

import os
import threading

import numpy as np
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_lock = threading.Lock()
_detector: Optional["YoloDetector"] = None


def _find_local_weights(weights: str) -> Optional[str]:
    """在本地查找权重文件，找不到返回 None（不触发下载、不导入 torch）。"""
    if not weights:
        return None
    candidates: List[Path] = []
    p = Path(weights)
    if p.is_absolute():
        candidates.append(p)
    else:
        candidates.append(p)
        candidates.append(Path("models") / "weights" / weights)
        # Ultralytics 常见缓存目录（不 import ultralytics，避免无权重时白加载 torch）
        home = Path.home()
        candidates.append(home / "AppData" / "Roaming" / "Ultralytics" / weights)
        candidates.append(home / ".config" / "Ultralytics" / weights)
    for c in candidates:
        try:
            if c.exists() and c.is_file():
                return str(c)
        except OSError:
            continue
    return None


class YoloDetector:
    def __init__(self, weights: str, conf: float, imgsz: int):
        self.conf = conf
        self.imgsz = imgsz
        self.model = None
        self.available = False
        self.error = ""
        self.weights_path = _find_local_weights(weights)
        if self.weights_path is None:
            self.error = f"weights not found locally: {weights} (auto-download disabled)"
            return
        try:
            from ultralytics import YOLO  # type: ignore

            self.model = YOLO(self.weights_path)
            self.available = True
        except Exception as e:  # noqa: BLE001
            self.error = f"{type(e).__name__}: {e}"

    def detect(
        self, image_bgr: np.ndarray
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        meta: Dict[str, Any] = {
            "available": self.available,
            "weights": self.weights_path,
            "conf": self.conf,
            "imgsz": self.imgsz,
        }
        if not self.available or self.model is None:
            meta["status"] = "unavailable"
            meta["error"] = self.error
            return [], meta
        try:
            results = self.model.predict(
                image_bgr, conf=self.conf, imgsz=self.imgsz, verbose=False
            )
        except Exception as e:  # noqa: BLE001
            meta["status"] = "inference_error"
            meta["error"] = f"{type(e).__name__}: {e}"
            return [], meta

        dets: List[Dict[str, Any]] = []
        best: Optional[Dict[str, Any]] = None
        r = results[0] if results else None
        if r is not None and getattr(r, "boxes", None) is not None:
            boxes = r.boxes
            names = getattr(r, "names", {}) or {}
            for i in range(len(boxes)):
                xyxy = boxes.xyxy[i].tolist()
                conf = float(boxes.conf[i])
                cls = int(boxes.cls[i])
                d = {
                    "bbox": [int(round(v)) for v in xyxy],
                    "confidence": round(conf, 4),
                    "class_id": cls,
                    "class_name": str(names.get(cls, cls)),
                }
                dets.append(d)
                if best is None or conf > best["confidence"]:
                    best = d
        meta["status"] = "ok"
        meta["num_detections"] = len(dets)
        meta["best"] = best
        return dets, meta


def get_detector() -> YoloDetector:
    global _detector
    if _detector is None:
        with _lock:
            if _detector is None:
                weights = os.getenv("AI_YOLO_WEIGHTS", "yolov8n.pt").strip() or "yolov8n.pt"
                conf = float(os.getenv("AI_YOLO_CONF", "0.25"))
                imgsz = int(os.getenv("AI_YOLO_IMGSZ", "640"))
                _detector = YoloDetector(weights, conf, imgsz)
    return _detector


def detect(image_bgr) -> Tuple[list, dict]:
    return get_detector().detect(image_bgr)
