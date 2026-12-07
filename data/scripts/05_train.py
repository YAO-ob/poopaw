"""
data/scripts/05_train.py
用 Ultralytics YOLOv8 微调「猫粪便检测」模型，并在 val / test 上评估 mAP。

参数建议（小数据集、单类、家庭场景）：
  - model:   yolov8n.pt（轻量，优先）或 yolov8s.pt（精度更高）
  - imgsz:   640
  - epochs:  150（配合 patience=20 早停，实际可能 60~100 就收敛）
  - batch:   16（有 GPU 时）；无 GPU 则建议降到 8 或用云端/Colab
  - device:  自动选择 CUDA，否则 CPU（CPU 训练较慢，仅调试用）
  - 数据增强：YOLOv8 内置 mosaic/mixup/hsv 等，已默认开启；
             另可先跑 03_augment.py 做离线增强扩充样本量。

用法：
  python 05_train.py
  python 05_train.py --model yolov8s.pt --epochs 200 --batch 8
  python 05_train.py --quick            # 冒烟测试：epochs=10, imgsz=320

评估：
  训练完成后自动在 val 与 test 上跑 model.val()，输出 mAP50 / mAP50-95 / P / R，
  结果保存到 data/runs/<name>/ 下的 results.png 与 metrics JSON。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

DATA_YAML = common.DATA_ROOT / "data.yaml"
RUNS_DIR = common.DATA_ROOT / "runs"
MODELS_DIR = common.DATA_ROOT / "models"


def pick_device() -> str:
    try:
        import torch  # type: ignore
        if torch.cuda.is_available():
            return "0"
        return "cpu"
    except Exception:
        return "cpu"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="yolov8n.pt",
                    choices=["yolov8n.pt", "yolov8s.pt", "yolov8m.pt"])
    ap.add_argument("--epochs", type=int, default=150)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--patience", type=int, default=20)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--name", default="yolov8n_feces")
    ap.add_argument("--quick", action="store_true", help="冒烟测试，小参数快跑")
    args = ap.parse_args()

    if args.quick:
        args.epochs, args.batch, args.imgsz, args.patience = 10, 8, 320, 5

    if not DATA_YAML.exists():
        print(f"[!] 未找到 {DATA_YAML}，请先运行 04_split_dataset.py。")
        sys.exit(1)

    device = pick_device() if args.device == "auto" else args.device
    print(f"[*] device = {device}  （若为 cpu，训练会很慢，建议用带 GPU 的机器/Colab）")

    try:
        from ultralytics import YOLO  # type: ignore
    except ImportError:
        print("[!] 未安装 ultralytics。请运行: pip install ultralytics")
        sys.exit(1)

    # 若本地 data/models/ 下有同名权重则优先用，否则 ultralytics 会自动下载
    local_model = MODELS_DIR / args.model
    model_path = str(local_model) if local_model.exists() else args.model

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    model = YOLO(model_path)

    print(f"[*] 开始训练: model={model_path} epochs={args.epochs} "
          f"batch={args.batch} imgsz={args.imgsz}")
    results = model.train(
        data=str(DATA_YAML),
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.imgsz,
        patience=args.patience,
        device=device,
        project=str(RUNS_DIR),
        name=args.name,
        exist_ok=True,
        # 小数据集：关闭过强的增强，保留基础几何/颜色抖动
        mosaic=0.5,
        mixup=0.0,
        hsv_h=0.015, hsv_s=0.5, hsv_v=0.4,
        degrees=10.0, translate=0.1, scale=0.3, fliplr=0.5,
        verbose=True,
    )

    # ---- 评估：val 与 test ----
    metrics = {}
    for split in ("val", "test"):
        try:
            m = model.val(data=str(DATA_YAML), split=split,
                          imgsz=args.imgsz, device=device,
                          project=str(RUNS_DIR), name=f"{args.name}_{split}",
                          exist_ok=True)
            metrics[split] = {
                "mAP50": float(getattr(m, "box.map50", 0.0)),
                "mAP50-95": float(getattr(m, "box.map", 0.0)),
                "precision": float(getattr(m, "box.mp", 0.0)),
                "recall": float(getattr(m, "box.mr", 0.0)),
            }
        except Exception as e:
            metrics[split] = {"error": str(e)}

    report_path = RUNS_DIR / args.name / "eval_metrics.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                           encoding="utf-8")

    print("\n================ 评估结果 ================")
    for split, mm in metrics.items():
        print(f"[{split}] {mm}")
    print(f"详细结果与曲线见: {RUNS_DIR / args.name}")
    print(f"指标 JSON: {report_path}")
    print("最佳权重通常在: runs/<name>/weights/best.pt")

    # ---- 快速推理冒烟：在一张 test 图上预测 ----
    test_imgs = common.list_images(common.IMAGES_DIR / "test")
    if test_imgs:
        try:
            pred = model.predict(str(test_imgs[0]), imgsz=args.imgsz,
                                 device=device, conf=0.25, verbose=False)
            n = len(pred[0].boxes) if pred else 0
            print(f"[冒烟] 对 {test_imgs[0].name} 预测到 {n} 个目标。")
        except Exception as e:
            print(f"[冒烟] 推理失败（不影响训练结果）: {e}")


if __name__ == "__main__":
    main()
