"""
data/scripts/01_download_external.py
下载 / 归集「公开粪便检测数据集」到 data/external/。

数据来源与许可（务必在论文中注明）：
  1) ScatSpotter（原 shitspotter）—— 狗粪便，可迁移到猫粪便检测
     - HuggingFace: https://huggingface.co/datasets/Erotemic/scatspotter
     - 论文: "ScatSpotter -- A Dog Poop Detection Dataset"
     - 许可: CC BY 4.0（需署名）
     - 注意: 全量约 42GB，脚本默认只下载一个子集（--limit 控制）。
  2) Roboflow Universe 上的粪便检测数据集（需手动下载，因 Roboflow 下载需 API Key）
     - "poop_y":        https://universe.roboflow.com/school-w7cce/poop_y   (CC BY 4.0)
     - "Pet Waste Detect": 在 Roboflow Universe 搜索同名                     (CC BY 4.0)
     - "cat dog poop":  在 Roboflow Universe 搜索                            (CC BY 4.0)
     手动下载 YOLOv8 格式 zip 后，解压到 data/external/roboflow_poop/ 即可。

环境变量：
  HF_TOKEN  可选，HuggingFace 访问令牌（公开数据集一般不需要）。

用法：
  python 01_download_external.py --limit 300
  # 仅校验/打印归集信息，不实际下载：
  python 01_download_external.py --dry-run

设计原则：网络在某些环境（如公司 SSL 代理）可能不可用。
本脚本的下载是「可选分支」：失败时会明确提示手动放置路径，绝不阻塞后续标注流程。
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

# 让脚本可直接 `python xxx.py` 运行（把 scripts/ 加入 sys.path）
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

SCATSPOTTER_REPO = "Erotemic/scatspotter"
SCATSPOTTER_DIR = common.EXTERNAL_DIR / "scatspotter"
ROBOFLOW_DIR = common.EXTERNAL_DIR / "roboflow_poop"

MANUAL_INSTRUCTIONS = f"""
========== 手动下载说明（网络失败时使用）==========
1. ScatSpotter：浏览器打开
   https://huggingface.co/datasets/Erotemic/scatspotter/tree/main
   下载若干张粪便图片（任意子目录均可），放到：
   {SCATSPOTTER_DIR}
   许可 CC BY 4.0，论文需署名原作者。

2. Roboflow 粪便数据集：打开 https://universe.roboflow.com ，
   搜索 "poop" / "cat dog poop" / "Pet Waste Detect"，
   进入数据集 -> Download -> 选择 "YOLOv8" 格式 -> 下载 zip，
   解压后把 images/ 与 labels/ 放到：
   {ROBOFLOW_DIR}
   （即 {ROBOFLOW_DIR / 'images'} 与 {ROBOFLOW_DIR / 'labels'}）
   这些数据集多为 CC BY 4.0，注意查看各数据集页面的具体许可。
===================================================
"""


def download_scatspotter(limit: int, dry_run: bool) -> int:
    """通过 huggingface_hub 下载 ScatSpotter 的一个图片子集。返回下载数量。"""
    try:
        from huggingface_hub import HfApi, hf_hub_download  # type: ignore
    except ImportError:
        print("[!] 未安装 huggingface_hub。请运行: pip install huggingface_hub")
        print(MANUAL_INSTRUCTIONS)
        return 0

    print(f"[*] 列举 HuggingFace 仓库 {SCATSPOTTER_REPO} 的文件（可能较慢）...")
    try:
        api = HfApi()
        files = api.list_repo_files(SCATSPOTTER_REPO, repo_type="dataset")
    except Exception as e:
        print(f"[!] 列举仓库失败: {e}")
        print(MANUAL_INSTRUCTIONS)
        return 0

    imgs = [f for f in files if f.lower().endswith(tuple(common.IMG_EXTS))]
    if not imgs:
        print("[!] 仓库中未找到图片文件，可能结构有变。")
        print(MANUAL_INSTRUCTIONS)
        return 0

    print(f"[*] 仓库共 {len(imgs)} 张图片，将下载 {min(limit, len(imgs))} 张。")
    random.seed(42)
    sample = random.sample(imgs, min(limit, len(imgs)))

    SCATSPOTTER_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    for i, rel in enumerate(sample, 1):
        dst = SCATSPOTTER_DIR / Path(rel).name
        if dst.exists():
            ok += 1
            continue
        if dry_run:
            print(f"  [dry] would download {rel}")
            ok += 1
            continue
        try:
            local = hf_hub_download(
                repo_id=SCATSPOTTER_REPO, repo_type="dataset",
                filename=rel, local_dir=str(SCATSPOTTER_DIR),
            )
            # local_dir 会保留子目录结构，把它扁平复制到根目录便于统一处理
            lp = Path(local)
            if lp != dst and lp.exists():
                dst.write_bytes(lp.read_bytes())
            ok += 1
        except Exception as e:
            print(f"  [!] 下载失败 {rel}: {e}")
        if i % 20 == 0:
            print(f"  ... 进度 {i}/{len(sample)}")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=300,
                    help="ScatSpotter 下载图片数量上限（默认 300，避免拉取 42GB 全量）")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不实际下载")
    args = ap.parse_args()

    common.EXTERNAL_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[*] 外部数据集根目录: {common.EXTERNAL_DIR}")
    print(f"    ScatSpotter -> {SCATSPOTTER_DIR}")
    print(f"    Roboflow    -> {ROBOFLOW_DIR}")

    n = download_scatspotter(args.limit, args.dry_run)
    print(f"[+] ScatSpotter 下载/确认 {n} 张。")

    # Roboflow 需要 API Key，统一走手动下载提示
    print(MANUAL_INSTRUCTIONS)
    print("[提示] 下载完成后，运行: python 02_vlm_autolabel.py  对所有图片做 VLM 初标。")


if __name__ == "__main__":
    main()
