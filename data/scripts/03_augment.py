"""
data/scripts/03_augment.py
数据增强：仅对训练集（images/train + labels/train）做增强，缓解样本少与类别不均衡。
增强手段：水平翻转、旋转(±15°)、亮度(±0.2)、高斯模糊。
所有几何变换会同步重算检测框坐标（像素级变换后再取轴对齐包围盒），保证标签正确。

依赖：Pillow（未安装时脚本会提示安装）。

用法：
  python 03_augment.py                      # 默认增强 train 集，原地写入
  python 03_augment.py --copies 4           # 每张原图生成 4 张增强图（默认 3）
  python 03_augment.py --dry-run            # 只统计，不写文件

注意：默认「原地写入」到 images/train 与 labels/train，便于训练直接读取。
若怕污染，可用 --output-images / --output-labels 指定独立目录。
"""
from __future__ import annotations

import argparse
import hashlib
import math
import random
import sys
from pathlib import Path
from typing import List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def rotate_points(points, angle_deg, cx, cy):
    """绕 (cx,cy) 旋转一组 (x,y) 点，返回新点列表。"""
    a = math.radians(angle_deg)
    cos, sin = math.cos(a), math.sin(a)
    out = []
    for x, y in points:
        dx, dy = x - cx, y - cy
        nx = cx + dx * cos - dy * sin
        ny = cy + dx * sin + dy * cos
        out.append((nx, ny))
    return out


def boxes_rotate(boxes_yolo, angle_deg, w, h):
    """boxes_yolo: [(cid,cx,cy,bw,bh)...] -> 旋转后的同名列表（轴对齐重算）。"""
    new = []
    cx0, cy0 = w / 2.0, h / 2.0
    for cid, cx, cy, bw, bh in boxes_yolo:
        x1, y1, x2, y2 = common.yolo_to_xyxy((cx, cy, bw, bh), w, h)
        corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        rc = rotate_points(corners, angle_deg, cx0, cy0)
        xs = [p[0] for p in rc]
        ys = [p[1] for p in rc]
        nx1, nx2 = max(0.0, min(xs)), min(float(w), max(xs))
        ny1, ny2 = max(0.0, min(ys)), min(float(h), max(ys))
        if nx2 <= nx1 or ny2 <= ny1:
            continue  # 旋转后框消失，丢弃
        ncx, ncy, nbw, nbh = common.xyxy_to_yolo((nx1, ny1, nx2, ny2), w, h)
        new.append((cid, ncx, ncy, nbw, nbh))
    return new


def boxes_hflip(boxes_yolo):
    return [(cid, 1.0 - cx, cy, bw, bh) for cid, cx, cy, bw, bh in boxes_yolo]


def apply_image(img, kind, val):
    """kind in {hflip, rotate, brightness, blur}。返回新图。"""
    from PIL import Image, ImageEnhance, ImageFilter  # type: ignore
    if kind == "hflip":
        return img.transpose(Image.FLIP_LEFT_RIGHT)
    if kind == "rotate":
        # expand=True 防止黑边裁掉目标；但会改变画布尺寸
        return img.rotate(val, expand=True, fillcolor=(0, 0, 0))
    if kind == "brightness":
        return ImageEnhance.Brightness(img).enhance(val)
    if kind == "blur":
        return img.filter(ImageFilter.GaussianBlur(radius=val))
    return img


# 每种变换的参数池
TRANSFORM_POOL = [
    ("hflip", 0),
    ("rotate", 12),
    ("rotate", -12),
    ("brightness", 0.8),
    ("brightness", 1.2),
    ("blur", 0.8),
]


def make_aug_variants(img_path: Path, label_path: Path, copies: int,
                      out_img_dir: Path, out_lbl_dir: Path, dry_run: bool) -> int:
    from PIL import Image  # type: ignore
    img = Image.open(img_path).convert("RGB")
    w, h = img.size
    boxes = common.read_yolo_labels(label_path)  # 无标签 = 背景图

    # 用 md5 替代 hash()：Python 默认开启 PYTHONHASHSEED 随机化，
    # hash() 跨进程不稳定会导致增强不可复现（论文复现实验的硬伤）。
    random.seed(int(hashlib.md5(img_path.name.encode("utf-8")).hexdigest()[:8], 16))
    pool = TRANSFORM_POOL * 2
    if copies <= 0:
        chosen = []
    elif copies <= len(pool):
        chosen = random.sample(pool, copies)
    else:
        chosen = random.choices(pool, k=copies)  # 超过池大小则有放回抽样

    written = 0
    for idx, (kind, val) in enumerate(chosen, 1):
        new_img = apply_image(img, kind, val)
        nw, nh = new_img.size
        if kind == "hflip":
            new_boxes = boxes_hflip(boxes)
        elif kind == "rotate":
            new_boxes = boxes_rotate(boxes, val, w, h)
            # 画布尺寸因 expand 变化，需按新尺寸重新归一化
            nb = []
            for cid, cx, cy, bw, bh in new_boxes:
                x1, y1, x2, y2 = common.yolo_to_xyxy((cx, cy, bw, bh), w, h)
                ncx, ncy, nbw, nbh = common.xyxy_to_yolo((x1, y1, x2, y2), nw, nh)
                nb.append((cid, ncx, ncy, nbw, nbh))
            new_boxes = nb
        else:
            new_boxes = boxes  # 亮度/模糊不改坐标

        stem = f"{img_path.stem}_aug{idx}"
        dst_img = out_img_dir / f"{stem}.jpg"
        dst_lbl = out_lbl_dir / f"{stem}.txt"
        if dry_run:
            written += 1
            continue
        try:
            new_img.save(dst_img, format="JPEG", quality=90)
            common.write_yolo_labels(dst_lbl, new_boxes)
            written += 1
        except Exception as e:
            print(f"  [!] {img_path.name} 增强失败: {e}")
    return written


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-images", default=str(common.IMAGES_DIR / "train"))
    ap.add_argument("--input-labels", default=str(common.HUMAN_LABEL_DIR / "train"))
    ap.add_argument("--output-images", default="", help="默认原地写回 input-images")
    ap.add_argument("--output-labels", default="", help="默认原地写回 input-labels")
    ap.add_argument("--copies", type=int, default=3, help="每张原图生成增强图数量")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    in_img = Path(args.input_images)
    in_lbl = Path(args.input_labels)
    out_img = Path(args.output_images) if args.output_images else in_img
    out_lbl = Path(args.output_labels) if args.output_labels else in_lbl
    for d in (out_img, out_lbl):
        d.mkdir(parents=True, exist_ok=True)

    if not in_img.exists():
        print(f"[!] 输入图片目录不存在: {in_img}")
        print("    请先运行 04_split_dataset.py 生成 train 划分。")
        sys.exit(1)

    imgs = common.list_images(in_img)
    print(f"[*] 训练集原图 {len(imgs)} 张，每张生成 {args.copies} 张增强图。")
    print(f"    图片 {in_img} -> {out_img}")
    print(f"    标签 {in_lbl} -> {out_lbl}")

    total = 0
    for img in imgs:
        lbl = in_lbl / f"{img.stem}.txt"
        if not lbl.exists():
            lbl = in_lbl / f"{img.stem}.txt"  # 背景图也增强（空标签）
        total += make_aug_variants(img, lbl, args.copies, out_img, out_lbl, args.dry_run)
    print(f"[+] 生成增强样本 {total} 张（dry_run={args.dry_run}）。")
    print("[下一步] 运行 05_train.py 开始训练。")


if __name__ == "__main__":
    main()
