"""
data/scripts/06_label_consistency.py
统计「VLM 辅助初标」与「人工修正标注」之间的一致率，作为论文实验数据。

对比对象：
  VLM 初标:   data/auto_labels/yolo/<stem>.txt
  人工标注:   data/labels/<stem>.txt          （LabelImg 修正后保存）

指标（论文可直接引用）：
  - 图片级：参与对比的图片数 / 完全一致图片数（框数相同且全部 IoU>=0.85）
  - 框级匹配（IoU>=0.5 且类别相同）：
      Precision = 匹配的 VLM 框 / VLM 总框
      Recall    = 匹配的 VLM 框 / 人工总框
      F1
  - 平均 IoU（匹配对）
  - 修正率：
      漏检率 = 人工新增框 / 人工总框        （VLM 没检出，人工补的）
      误检率 = 人工删除框 / VLM 总框        （VLM 检出但人工删掉的）
      调整率 = IoU∈[0.5,0.85) 的匹配框 / 匹配框  （框位置/大小被人工调整）

输出：
  data/consistency_report.md   论文可用的表格与结论
  data/consistency_report.json 原始数据

用法：
  python 06_label_consistency.py
  python 06_label_consistency.py --iou 0.5
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

MD_OUT = common.DATA_ROOT / "consistency_report.md"
JSON_OUT = common.DATA_ROOT / "consistency_report.json"


def build_image_index():
    idx = {}
    for d in (common.RAW_DIR, common.EXTERNAL_DIR):
        for img in common.list_images(d):
            idx.setdefault(img.stem, img)
    return idx


def get_size(stem, img_idx):
    """优先从 VLM 的 json 读尺寸，其次读图片。"""
    jp = common.AUTO_LABEL_DIR / f"{stem}.json"
    if jp.exists():
        try:
            obj = json.loads(jp.read_text(encoding="utf-8"))
            if obj.get("width") and obj.get("height"):
                return obj["width"], obj["height"]
        except Exception:
            pass
    img = img_idx.get(stem)
    if img:
        return common.get_image_size(img)
    return 0, 0


def match_boxes(auto_boxes, human_boxes, w, h, iou_thresh):
    """返回 (matches: [(a_idx,h_idx,iou)], unmatched_auto, unmatched_human)。
    贪心：按 IoU 降序匹配，类别需一致。"""
    pairs = []
    for ai, (ca, *ba) in enumerate(auto_boxes):
        a_xyxy = common.yolo_to_xyxy(tuple(ba), w, h)
        for hi, (ch, *bh) in enumerate(human_boxes):
            if ca != ch:
                continue
            h_xyxy = common.yolo_to_xyxy(tuple(bh), w, h)
            iou = common.iou_xyxy(a_xyxy, h_xyxy)
            if iou >= iou_thresh:
                pairs.append((iou, ai, hi))
    pairs.sort(reverse=True)
    used_a, used_h = set(), set()
    matches = []
    for iou, ai, hi in pairs:
        if ai in used_a or hi in used_h:
            continue
        used_a.add(ai)
        used_h.add(hi)
        matches.append((ai, hi, iou))
    unmatched_a = [i for i in range(len(auto_boxes)) if i not in used_a]
    unmatched_h = [i for i in range(len(human_boxes)) if i not in used_h]
    return matches, unmatched_a, unmatched_h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iou", type=float, default=0.5, help="匹配 IoU 阈值")
    ap.add_argument("--perfect-iou", type=float, default=0.85,
                    help="判定为『无需调整』的 IoU 下限")
    args = ap.parse_args()

    img_idx = build_image_index()

    stems = set()
    for p in common.AUTO_LABEL_YOLO_DIR.glob("*.txt"):
        stems.add(p.stem)
    # 只统计「同时有 VLM 初标和人工标注」的图片
    pairs = []
    for s in sorted(stems):
        human = common.HUMAN_LABEL_DIR / f"{s}.txt"
        if human.exists():
            pairs.append(s)

    if not pairs:
        print("[!] 没有可对比的样本：需要 data/auto_labels/yolo 与 data/labels 都有同名 txt。")
        print("    流程：02 VLM 初标 -> LabelImg 修正保存到 data/labels -> 运行本脚本。")
        sys.exit(1)

    tot_auto = tot_human = tot_match = 0
    sum_iou = 0.0
    n_match_pairs = 0
    tot_added = tot_deleted = tot_adjusted = 0
    perfect_images = 0
    rows = []

    for s in pairs:
        auto = common.read_yolo_labels(common.AUTO_LABEL_YOLO_DIR / f"{s}.txt")
        human = common.read_yolo_labels(common.HUMAN_LABEL_DIR / f"{s}.txt")
        w, h = get_size(s, img_idx)
        if w <= 0 or h <= 0:
            w, h = 640, 640  # 无法取尺寸时用占位（归一化坐标不受影响，IoU 仍可比）
        matches, ua, uh = match_boxes(auto, human, w, h, args.iou)

        n_auto = len(auto)
        n_human = len(human)
        n_match = len(matches)
        ious = [m[2] for m in matches]
        mean_iou = sum(ious) / len(ious) if ious else 0.0
        adjusted = sum(1 for i in ious if args.iou <= i < args.perfect_iou)
        perfect = (n_auto == n_human == n_match and
                   all(i >= args.perfect_iou for i in ious))
        if perfect:
            perfect_images += 1

        prec = n_match / n_auto if n_auto else 0.0
        rec = n_match / n_human if n_human else 0.0

        tot_auto += n_auto
        tot_human += n_human
        tot_match += n_match
        sum_iou += sum(ious)
        n_match_pairs += n_match
        tot_added += len(uh)   # 人工新增（VLM 漏检）
        tot_deleted += len(ua)  # 人工删除（VLM 误检）
        tot_adjusted += adjusted

        rows.append({
            "image": s, "n_auto": n_auto, "n_human": n_human,
            "matched": n_match, "mean_iou": round(mean_iou, 3),
            "precision": round(prec, 3), "recall": round(rec, 3),
            "added": len(uh), "deleted": len(ua), "adjusted": adjusted,
        })

    overall_prec = tot_match / tot_auto if tot_auto else 0.0
    overall_rec = tot_match / tot_human if tot_human else 0.0
    overall_f1 = (2 * overall_prec * overall_rec / (overall_prec + overall_rec)
                  if (overall_prec + overall_rec) else 0.0)
    overall_mean_iou = sum_iou / n_match_pairs if n_match_pairs else 0.0
    miss_rate = tot_added / tot_human if tot_human else 0.0
    fp_rate = tot_deleted / tot_auto if tot_auto else 0.0
    adjust_rate = tot_adjusted / tot_match if tot_match else 0.0
    perfect_rate = perfect_images / len(pairs) if pairs else 0.0

    summary = {
        "n_images_compared": len(pairs),
        "n_vlm_boxes": tot_auto,
        "n_human_boxes": tot_human,
        "n_matched": tot_match,
        "precision": round(overall_prec, 4),
        "recall": round(overall_rec, 4),
        "f1": round(overall_f1, 4),
        "mean_iou_matched": round(overall_mean_iou, 4),
        "miss_rate_vlm": round(miss_rate, 4),
        "false_positive_rate_vlm": round(fp_rate, 4),
        "box_adjust_rate": round(adjust_rate, 4),
        "perfect_image_rate": round(perfect_rate, 4),
        "iou_threshold": args.iou,
        "perfect_iou": args.perfect_iou,
        "per_image": rows,
    }
    JSON_OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    # ---- 生成 Markdown 报告 ----
    lines = []
    lines.append("# AI 辅助标注 vs 人工标注 一致率报告\n")
    lines.append(f"> 匹配 IoU 阈值 = {args.iou}，『无需调整』IoU 下限 = {args.perfect_iou}\n")
    lines.append("## 汇总（论文实验数据）\n")
    lines.append("| 指标 | 数值 |")
    lines.append("| --- | --- |")
    lines.append(f"| 对比图片数 | {summary['n_images_compared']} |")
    lines.append(f"| VLM 初标框总数 | {summary['n_vlm_boxes']} |")
    lines.append(f"| 人工标注框总数 | {summary['n_human_boxes']} |")
    lines.append(f"| 匹配框数 (IoU≥{args.iou}) | {summary['n_matched']} |")
    lines.append(f"| Precision | {summary['precision']} |")
    lines.append(f"| Recall | {summary['recall']} |")
    lines.append(f"| F1 | {summary['f1']} |")
    lines.append(f"| 匹配框平均 IoU | {summary['mean_iou_matched']} |")
    lines.append(f"| VLM 漏检率（人工新增 / 人工总框）| {summary['miss_rate_vlm']} |")
    lines.append(f"| VLM 误检率（人工删除 / VLM 总框）| {summary['false_positive_rate_vlm']} |")
    lines.append(f"| 框调整率（IoU∈[{args.iou},{args.perfect_iou}) / 匹配框）| {summary['box_adjust_rate']} |")
    lines.append(f"| 完全一致图片占比 | {summary['perfect_image_rate']} |")
    lines.append("")
    lines.append("## 逐图明细\n")
    lines.append("| image | VLM框 | 人工框 | 匹配 | 平均IoU | P | R | 新增 | 删除 | 调整 |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in rows:
        lines.append(f"| {r['image']} | {r['n_auto']} | {r['n_human']} | "
                     f"{r['matched']} | {r['mean_iou']} | {r['precision']} | "
                     f"{r['recall']} | {r['added']} | {r['deleted']} | {r['adjusted']} |")
    lines.append("")
    lines.append("## 结论模板（可改写后放入论文）\n")
    lines.append(
        f"本实验在 {summary['n_images_compared']} 张家庭猫砂盆图像上对比了 VLM 辅助初标与人工标注。"
        f"以 IoU≥{args.iou} 为匹配标准，VLM 初标与人工标注的框级 Precision 为 "
        f"{summary['precision']}、Recall 为 {summary['recall']}、F1 为 {summary['f1']}，"
        f"匹配框平均 IoU 为 {summary['mean_iou_matched']}。"
        f"VLM 漏检率 {summary['miss_rate_vlm']}、误检率 {summary['false_positive_rate_vlm']}，"
        f"约 {int(summary['box_adjust_rate']*100)}% 的匹配框经人工微调。"
        "结果表明，VLM 辅助标注可显著减少人工框选工作量，但仍需人工校验以保证数据质量。\n"
    )
    MD_OUT.write_text("\n".join(lines), encoding="utf-8")

    print(f"[+] 对比图片 {len(pairs)} 张，VLM框 {tot_auto} / 人工框 {tot_human} / 匹配 {tot_match}")
    print(f"    Precision={overall_prec:.4f} Recall={overall_rec:.4f} F1={overall_f1:.4f} "
          f"meanIoU={overall_mean_iou:.4f}")
    print(f"[+] 报告已生成:")
    print(f"    {MD_OUT}")
    print(f"    {JSON_OUT}")


if __name__ == "__main__":
    main()
