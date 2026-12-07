"""
data/scripts/02_vlm_autolabel.py
VLM 辅助自动标注：对 data/raw 与 data/external 中未标注的图片打「初标」，
输出：
  - data/auto_labels/<stem>.json   完整中间结果（框 / 颜色 / 形状 / 置信度 / 来源 / 尺寸）
  - data/auto_labels/yolo/<stem>.txt  预标注的 YOLO 标签，供 LabelImg 直接加载修改

设计：可断点续跑（已存在 json 则跳过）；单张失败不影响整体，失败记录到 fail.log。

环境变量（见 common.get_vlm_config）：
  VLM_BASE_URL   OpenAI 兼容端点，如通义 https://dashscope.aliyuncs.com/compatible-mode/v1
  VLM_API_KEY    接口密钥
  VLM_MODEL      模型名，如 qwen-vl-plus / glm-4v / gpt-4o-mini

用法：
  python 02_vlm_autolabel.py
  python 02_vlm_autolabel.py --min-confidence 0.6   # 过滤低置信框（默认不过滤，全部交人工）
  python 02_vlm_autolabel.py --force                 # 重新标注已处理过的图片
"""
from __future__ import annotations

import argparse
import sys
import time
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

PROMPT_PATH = common.DATA_ROOT / "prompts" / "vlm_annotate.txt"
FAIL_LOG = common.AUTO_LABEL_DIR / "fail.log"


def sources() -> list[Path]:
    """需要标注的图片来源目录：真实样本 raw + 公开样本 external。"""
    return [common.RAW_DIR, common.EXTERNAL_DIR]


def collect_images() -> list[Path]:
    imgs: list[Path] = []
    for d in sources():
        imgs.extend(common.list_images(d))
    return imgs


def source_tag(img: Path) -> str:
    try:
        rel = img.relative_to(common.DATA_ROOT)
        return str(rel).replace("\\", "/")
    except ValueError:
        return img.name


def label_one(img: Path, min_conf: float, force: bool) -> str:
    stem = img.stem
    json_path = common.AUTO_LABEL_DIR / f"{stem}.json"
    yolo_path = common.AUTO_LABEL_YOLO_DIR / f"{stem}.txt"

    if json_path.exists() and not force:
        return "skip"

    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    t0 = time.time()
    try:
        text = common.call_vlm(prompt, img)
    except Exception as e:
        with FAIL_LOG.open("a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%F %T')}] {img} -> VLM调用失败: {e}\n")
        return "fail_vlm"

    parsed = common.extract_json(text)
    if not isinstance(parsed, dict) or "detections" not in parsed:
        with FAIL_LOG.open("a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%F %T')}] {img} -> JSON解析失败: {text[:200]}\n")
        return "fail_parse"

    w, h = common.get_image_size(img)
    detections = []
    yolo_boxes = []
    for det in parsed.get("detections", []):
        bbox = det.get("bbox")
        if not (isinstance(bbox, list) and len(bbox) == 4):
            continue
        try:
            cx, cy, bw, bh = [float(x) for x in bbox]
        except (TypeError, ValueError):
            continue
        # 归一化坐标合法性裁剪
        cx = max(0.0, min(1.0, cx))
        cy = max(0.0, min(1.0, cy))
        bw = max(0.0, min(1.0, bw))
        bh = max(0.0, min(1.0, bh))
        conf = float(det.get("confidence", 1.0))
        if conf < min_conf:
            continue
        cls_name = str(det.get("class", "feces")).strip()
        cls_id = common.NAME2ID.get(cls_name, 0)  # 当前阶段统一映射到 feces(0)
        record = {
            "bbox": [cx, cy, bw, bh],
            "class_id": cls_id,
            "class_name": cls_name,
            "color": det.get("color", ""),
            "shape": det.get("shape", ""),
            "confidence": round(conf, 4),
        }
        detections.append(record)
        yolo_boxes.append((cls_id, cx, cy, bw, bh))

    out = {
        "image": source_tag(img),
        "width": w,
        "height": h,
        "vlm_model": common.get_vlm_config()["model"],
        "n_detections": len(detections),
        "detections": detections,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    common.AUTO_LABEL_DIR.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    common.write_yolo_labels(yolo_path, yolo_boxes)
    return "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-confidence", type=float, default=0.0,
                    help="只保留置信度 >= 该值的框（默认 0.0，全部交人工校验）")
    ap.add_argument("--force", action="store_true", help="重新标注已处理的图片")
    ap.add_argument("--limit", type=int, default=0, help="仅处理前 N 张（调试用）")
    args = ap.parse_args()

    if not common.get_vlm_config()["api_key"]:
        print("[!] 未设置 VLM_API_KEY。请先设置环境变量后再运行，例如：")
        print('    PowerShell: $env:VLM_API_KEY="sk-..."')
        print("    兼容服务用 VLM_BASE_URL / VLM_MODEL 指向。")
        sys.exit(1)

    imgs = collect_images()
    if args.limit:
        imgs = imgs[: args.limit]
    print(f"[*] 待标注图片 {len(imgs)} 张（来源: raw + external）。")
    print(f"[*] 输出 JSON -> {common.AUTO_LABEL_DIR}")
    print(f"[*] 输出 YOLO 预标注 -> {common.AUTO_LABEL_YOLO_DIR}（供 LabelImg 加载）")

    stats = {"ok": 0, "skip": 0, "fail_vlm": 0, "fail_parse": 0}
    for i, img in enumerate(imgs, 1):
        st = label_one(img, args.min_confidence, args.force)
        stats[st] = stats.get(st, 0) + 1
        if i % 10 == 0 or st.startswith("fail"):
            print(f"  [{i}/{len(imgs)}] {img.name}: {st}")
    print("[+] 完成:", stats)
    if stats.get("fail_vlm") or stats.get("fail_parse"):
        print(f"[!] 失败明细见 {FAIL_LOG}")
    print("[下一步] 用 LabelImg 打开 data/auto_labels/yolo 的预标注，人工修正后")
    print("         保存到 data/labels（同名 txt），再运行 04_split_dataset.py。")


if __name__ == "__main__":
    main()
