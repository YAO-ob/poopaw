"""
data/scripts/common.py
公共工具：图片列举、VLM 调用、YOLO 坐标转换、IoU 计算。
仅依赖 Python 标准库（urllib / json / base64），不强制依赖第三方库，
便于在任意 Python 环境（含后端 .venv 或全局环境）直接运行。
"""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.request
import urllib.error
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional

# ---------- 路径常量（相对 data/ 根）----------
DATA_ROOT = Path(__file__).resolve().parent.parent  # data/
RAW_DIR = DATA_ROOT / "raw"
EXTERNAL_DIR = DATA_ROOT / "external"
AUTO_LABEL_DIR = DATA_ROOT / "auto_labels"
AUTO_LABEL_YOLO_DIR = AUTO_LABEL_DIR / "yolo"
HUMAN_LABEL_DIR = DATA_ROOT / "labels"
AUGMENTED_DIR = DATA_ROOT / "augmented"
IMAGES_DIR = DATA_ROOT / "images"

IMG_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# 类别定义：第一阶段只做「粪便」单类检测，保证检测可用为第一目标。
# 后续可扩展：0:feces 1:soft 2:blood 3:constipation 等。
CLASS_NAMES = ["feces"]
NAME2ID = {n: i for i, n in enumerate(CLASS_NAMES)}


# ---------- 图片工具 ----------
def list_images(folder: Path) -> List[Path]:
    """递归列举目录下所有图片，按文件名排序，保证可复现。"""
    if not folder.exists():
        return []
    out = []
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.suffix.lower() in IMG_EXTS:
            out.append(p)
    return out


def image_to_base64(path: Path, max_side: int = 1280, quality: int = 85) -> str:
    """读取图片并转 base64；过大则等比缩小，控制 VLM 输入 token 量。
    优先用 Pillow；若未安装则直接读原文件（不缩放）。
    """
    try:
        from PIL import Image  # type: ignore
        img = Image.open(path)
        img = img.convert("RGB")
        w, h = img.size
        scale = min(1.0, max_side / max(w, h))
        if scale < 1.0:
            img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        # Pillow 不可用：直接编码原图
        return base64.b64encode(path.read_bytes()).decode("ascii")


def get_image_size(path: Path) -> Tuple[int, int]:
    """返回 (width, height)。优先 Pillow，失败时尝试读文件头。"""
    try:
        from PIL import Image  # type: ignore
        with Image.open(path) as im:
            return im.size  # (w, h)
    except Exception:
        return (0, 0)


# ---------- 坐标转换 ----------
def xyxy_to_yolo(box: Tuple[float, float, float, float], w: int, h: int
                 ) -> Tuple[float, float, float, float]:
    """像素坐标 [x1,y1,x2,y2] -> YOLO 归一化 [cx,cy,bw,bh]。"""
    x1, y1, x2, y2 = box
    x1, x2 = sorted((x1, x2))
    y1, y2 = sorted((y1, y2))
    bw = (x2 - x1) / w
    bh = (y2 - y1) / h
    cx = (x1 + x2) / 2 / w
    cy = (y1 + y2) / 2 / h
    return (cx, cy, bw, bh)


def yolo_to_xyxy(box: Tuple[float, float, float, float], w: int, h: int
                 ) -> Tuple[float, float, float, float]:
    cx, cy, bw, bh = box
    x1 = (cx - bw / 2) * w
    y1 = (cy - bh / 2) * h
    x2 = (cx + bw / 2) * w
    y2 = (cy + bh / 2) * h
    return (x1, y1, x2, y2)


def iou_xyxy(a: Tuple[float, float, float, float],
             b: Tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


# ---------- YOLO 标签读写 ----------
def read_yolo_labels(path: Path) -> List[Tuple[int, float, float, float, float]]:
    """读取 YOLO 标签文件 -> [(class_id, cx, cy, bw, bh), ...]。"""
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 5:
            continue
        try:
            cid = int(parts[0])
            vals = [float(x) for x in parts[1:5]]
            out.append((cid, *vals))
        except ValueError:
            continue
    return out


def write_yolo_labels(path: Path,
                      boxes: List[Tuple[int, float, float, float, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for cid, cx, cy, bw, bh in boxes:
        lines.append(f"{cid} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


# ---------- VLM 调用（OpenAI 兼容接口）----------
def get_vlm_config() -> Dict[str, str]:
    """从环境变量读取 VLM 配置，便于接入通义/豆包/GLM/Ollama 等兼容服务。"""
    return {
        "base_url": os.environ.get("VLM_BASE_URL", "https://api.openai.com/v1"),
        "api_key": os.environ.get("VLM_API_KEY", ""),
        "model": os.environ.get("VLM_MODEL", "gpt-4o-mini"),
        "timeout": int(os.environ.get("VLM_TIMEOUT", "60")),
        "allow_insecure": os.environ.get("VLM_ALLOW_INSECURE", "0") == "1",
    }


def call_vlm(prompt: str, image_path: Path,
             system: Optional[str] = None) -> str:
    """调用 OpenAI 兼容的多模态对话接口，返回模型文本。"""
    cfg = get_vlm_config()
    if not cfg["api_key"]:
        raise RuntimeError(
            "未设置 VLM_API_KEY 环境变量。请设置后重试，"
            "或使用支持的兼容服务（通义/豆包/GLM/Ollama），"
            "通过 VLM_BASE_URL / VLM_MODEL 指向对应端点。"
        )
    b64 = image_to_base64(image_path)
    content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
    content.append({
        "type": "image_url",
        "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
    })
    messages: List[Dict[str, Any]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": content})

    payload = json.dumps({
        "model": cfg["model"],
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": 1024,
        "response_format": {"type": "json_object"},
    }).encode("utf-8")

    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    req = urllib.request.Request(url, data=payload, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {cfg['api_key']}")

    ctx = None
    if cfg["allow_insecure"]:
        import ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

    try:
        with urllib.request.urlopen(req, timeout=cfg["timeout"], context=ctx) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"VLM HTTP {e.code}: {body[:300]}") from e


def extract_json(text: str) -> Any:
    """从模型输出中容错提取 JSON 对象/数组。"""
    text = text.strip()
    # 去掉可能的 ```json 围栏
    if text.startswith("```"):
        text = text.split("```", 2)[1] if text.count("```") >= 2 else text
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 尝试截取第一个 { 到最后一个 }
        s = text.find("{")
        e = text.rfind("}")
        if s != -1 and e != -1 and e > s:
            try:
                return json.loads(text[s:e + 1])
            except json.JSONDecodeError:
                return None
        return None
