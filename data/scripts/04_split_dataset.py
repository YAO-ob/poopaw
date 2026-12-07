"""
data/scripts/04_split_dataset.py
把「已人工标注」的图片按 70/15/15 划分为 train/val/test，
并组织成 YOLO 目录结构：
  data/images/{train,val,test}
  data/labels/{train,val,test}
同时生成 data/data.yaml 与 data/split_manifest.json（可复现）。

标签来源优先级：
  1) data/labels/<stem>.txt        （人工修正后的最终标签，推荐）
  2) data/auto_labels/yolo/<stem>.txt  （仅当加 --allow-auto 时作为兜底，未人工复核）

划分策略：按来源（raw 真实样本 / external 公开样本）分层抽样，
保证 val/test 都含有真实家庭猫砂盆照片，评估更贴近目标场景。

用法：
  python 04_split_dataset.py
  python 04_split_dataset.py --allow-auto          # 未人工标注的图也用 VLM 初标纳入
  python 04_split_dataset.py --train 0.7 --val 0.15 --test 0.15
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

DATA_YAML = common.DATA_ROOT / "data.yaml"
MANIFEST = common.DATA_ROOT / "split_manifest.json"


def find_label_for(img: Path, allow_auto: bool) -> Path | None:
    stem = img.stem
    human = common.HUMAN_LABEL_DIR / f"{stem}.txt"
    if human.exists():
        return human
    if allow_auto:
        auto = common.AUTO_LABEL_YOLO_DIR / f"{stem}.txt"
        if auto.exists():
            return auto
    return None


def collect(allow_auto: bool):
    """返回 [(img_path, label_path, source_tag), ...]"""
    items = []
    for src_dir in (common.RAW_DIR, common.EXTERNAL_DIR):
        for img in common.list_images(src_dir):
            lbl = find_label_for(img, allow_auto)
            if lbl is None:
                continue
            tag = "raw" if src_dir == common.RAW_DIR else "external"
            items.append((img, lbl, tag))
    return items


def stratified_split(items, train_r, val_r, test_r, seed):
    rng = random.Random(seed)
    by_src: dict[str, list] = {}
    for it in items:
        by_src.setdefault(it[2], []).append(it)
    splits = {"train": [], "val": [], "test": []}
    for src, group in by_src.items():
        rng.shuffle(group)
        n = len(group)
        n_tr = int(round(n * train_r))
        n_va = int(round(n * val_r))
        # 小样本兜底：每组 >=3 张时，val / test 至少各保留 1 张，从 train 借
        if n >= 3:
            if n_va < 1:
                n_va = 1
            n_te = n - n_tr - n_va
            if n_te < 1:
                n_te = 1
                n_tr = n - n_va - n_te
                if n_tr < 1:
                    n_tr = 1
                    n_va = n - n_tr - n_te
        else:
            n_te = max(0, n - n_tr - n_va)
        splits["train"].extend(group[:n_tr])
        splits["val"].extend(group[n_tr:n_tr + n_va])
        splits["test"].extend(group[n_tr + n_va:n_tr + n_va + n_te])
    return splits


def copy_split(split_name, items):
    dst_img = common.IMAGES_DIR / split_name
    dst_lbl = common.HUMAN_LABEL_DIR / split_name
    for d in (dst_img, dst_lbl):
        d.mkdir(parents=True, exist_ok=True)
    manifest = []
    for img, lbl, tag in items:
        ext = img.suffix.lower()
        if ext not in common.IMG_EXTS:
            ext = ".jpg"
        dst_i = dst_img / img.name
        dst_l = dst_lbl / f"{img.stem}.txt"
        shutil.copy2(img, dst_i)
        shutil.copy2(lbl, dst_l)
        manifest.append({
            "image": img.name,
            "label": f"{img.stem}.txt",
            "source": tag,
            "n_boxes": len(common.read_yolo_labels(lbl)),
        })
    return manifest


def write_data_yaml():
    abs_root = common.DATA_ROOT.resolve()
    # 统一正斜杠，避免 Windows 反斜杠转义问题
    root_str = str(abs_root).replace("\\", "/")
    names_str = "\n".join(f"  {i}: {n}" for i, n in enumerate(common.CLASS_NAMES))
    content = (
        f"# YOLOv8 数据集配置 —— 猫粪便检测（第一阶段：单类 feces）\n"
        f"# 由 04_split_dataset.py 自动生成，可按需修改 path\n"
        f"path: {root_str}\n"
        f"train: images/train\n"
        f"val: images/val\n"
        f"test: images/test\n"
        f"nc: {len(common.CLASS_NAMES)}\n"
        f"names:\n{names_str}\n"
    )
    DATA_YAML.write_text(content, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=float, default=0.70)
    ap.add_argument("--val", type=float, default=0.15)
    ap.add_argument("--test", type=float, default=0.15)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--allow-auto", action="store_true",
                    help="未人工标注的图片也用 VLM 初标纳入训练（不推荐用于正式实验）")
    args = ap.parse_args()

    s = args.train + args.val + args.test
    if abs(s - 1.0) > 1e-6:
        print(f"[!] train+val+test = {s}，需等于 1.0")
        sys.exit(1)

    items = collect(args.allow_auto)
    if not items:
        print("[!] 未找到任何带标签的图片。")
        print("    请先：1) 把照片放进 data/raw；2) 运行 02_vlm_autolabel.py；"
              "3) 用 LabelImg 修正标签保存到 data/labels/。")
        sys.exit(1)

    n_raw = sum(1 for _, _, t in items if t == "raw")
    n_ext = sum(1 for _, _, t in items if t == "external")
    print(f"[*] 共 {len(items)} 张带标签图片（真实 raw={n_raw}, 公开 external={n_ext}）。")

    splits = stratified_split(items, args.train, args.val, args.test, args.seed)
    full_manifest = {}
    for name in ("train", "val", "test"):
        m = copy_split(name, splits[name])
        full_manifest[name] = m
        print(f"    {name}: {len(m)} 张")

    write_data_yaml()
    MANIFEST.write_text(json.dumps(full_manifest, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    print(f"[+] 已生成 {DATA_YAML} 与 {MANIFEST}")
    print("[下一步] 先运行 03_augment.py 增强训练集，再运行 05_train.py 训练。")


if __name__ == "__main__":
    main()
