# YOLOv8 微调 —— Colab 训练操作指引

> 适用场景：本地电脑没有 NVIDIA GPU，用 Google Colab 的免费 T4 显卡训练猫粪便检测模型。
> 训练产物是一个 `best.pt` 权重文件，放回 `backend/` 即可让后端的粪便定位更精准。
> 这一步是**纯增强**：没权重后端也能跑（自动降级用整图分析），有了效果更好、答辩多一个技术亮点。

---

## 📦 本次数据集状态（已就位，可直接训练）

本次使用 **Roboflow `lakka/poop-tiqfh` v6**（CC BY 4.0 许可），已下载并打包：

- 本地 zip：`data/poop_v6_colab.zip`（332 MB，已重新打包为顶层 `poop_v6/` 的结构）
- 规模：4719 张图 + 对应标注，已划分 **train 4227 / valid 205 / test 287**
- 单类：`poop`（即粪便，对应项目里的 `feces`）
- 来源：https://universe.roboflow.com/lakka/poop-tiqfh/dataset/6 （论文/答辩需注明 CC BY 4.0）

> 本地已用 300 张子集做 CPU 冒烟验证：数据可正常读取、训练可启动、能产出权重、能评估。
> 上 Colab 只需把 `poop_v6_colab.zip` 传上去，无需再做数据准备。

> 后续你自己标注的真实猫砂盆照片，可混进 `poop_v6/train/images` + `poop_v6/train/labels` 再训一版，泛化更好。

---

## 1. 开 Colab 并启用 GPU

1. 打开 https://colab.research.google.com → 「新建笔记本」
2. 菜单 **代码执行程序 → 更改运行时类型 → 硬件加速器：T4 GPU** → 保存
3. 第一个代码格验证 GPU 是否就位：

```python
!nvidia-smi
```

看到 `Tesla T4` 即成功。如果提示找不到命令或没 GPU，说明运行时没切过去，重做第 2 步。

---

## 2. 上传数据集 + 修正路径（自包含，无需拉仓库）

### 2.1 上传 zip

Colab 左侧文件面板（文件夹图标）→ 点 **上传** 按钮 → 选择本地的 `data/poop_v6_colab.zip`。
等上传完成（332 MB 约 2–5 分钟，看网速）。**上传期间别关页面、别断网。**

### 2.2 解压 + 修正路径

上传完成后，新建代码格跑：

```python
!unzip -o /content/poop_v6_colab.zip -d /content

# 修正 data.yaml 里的 path（本地写的是 Windows 绝对路径，Colab 上要改）
import yaml, os
p = "/content/poop_v6/data.yaml"
d = yaml.safe_load(open(p))
d["path"] = "/content/poop_v6"
yaml.safe_dump(d, open(p, "w"), allow_unicode=True, sort_keys=False)
print(open(p).read())

# 验证数据就位
for s in ["train", "valid", "test"]:
    n = len(os.listdir(f"/content/poop_v6/{s}/images"))
    print(f"{s}: {n} imgs")
```

应输出 `train: 4227 / valid: 205 / test: 287`。对上就说明数据 OK。

> 数据大、不想用浏览器传？也可以先传到 Google Drive，再在 Colab 挂载 Drive 复制。但浏览器直传最简单。

---

## 3. 装依赖

```python
!pip install -q ultralytics
import torch
print("CUDA available:", torch.cuda.is_available())   # 应为 True
```

Colab 自带 torch + CUDA，不用重装。`True` 说明 GPU 可用。

---

## 4. 训练（核心，就这一段）

```python
from ultralytics import YOLO

model = YOLO("yolov8n.pt")   # 自动下载预训练权重
results = model.train(
    data="/content/poop_v6/data.yaml",
    epochs=150,        # 配合 patience=20 早停，实际常 60~100 收敛
    batch=16,          # T4 够；若 OOM 降到 8
    imgsz=640,
    patience=20,       # 20 个 epoch 指标不涨就自动停
    device=0,          # 用 GPU
    project="/content/runs",
    name="yolov8n_feces",
    exist_ok=True,
    # 以下增强参数针对单类小目标调过（与项目 05_train.py 一致）
    mosaic=0.5, mixup=0.0,
    hsv_h=0.015, hsv_s=0.5, hsv_v=0.4,
    degrees=10.0, translate=0.1, scale=0.3, fliplr=0.5,
    verbose=True,
)
```

**T4 上约 2–4 小时**。运行时会实时打印每个 epoch 的 loss 和 mAP。**别关页面**，免费版回收前训完即可。

想更准（更慢、权重更大）：把 `model` 改成 `"yolov8s.pt"`，`epochs` 加到 200。

---

## 5. 评估 + 下载权重

训练结束后，跑这一格看 test 集指标：

```python
m = model.val(data="/content/poop_v6/data.yaml", split="test",
              imgsz=640, device=0)
print("mAP50   :", m.box.map50)
print("mAP50-95:", m.box.map)
print("P       :", m.box.mp)
print("R       :", m.box.mr)
```

然后在左侧文件面板下载（**训完立刻下，Colab 会回收**）：

- `/content/runs/yolov8n_feces/weights/best.pt` ← **最重要，最佳权重**
- `/content/runs/yolov8n_feces/results.png` ← 训练曲线（论文素材）
- `/content/runs/yolov8n_feces/results.csv` ← 逐 epoch 指标（论文素材）

右键文件 → 下载。`best.pt` 下完发给我，我帮你部署回后端验证。

> ⚠️ Colab 免费版有回收限制，训练一结束**立刻下载 best.pt**，别等。

---

## 6. 部署回后端（本地操作，权重下完后做）

### 6.1 放权重

`backend/.gitignore` 已排除 `*.pt`，所以权重不进 git，手动放：

```powershell
# 在仓库根目录执行
New-Item -ItemType Directory -Force -Path backend\models\weights
# 把下载的 best.pt 重命名为 yolov8n_feces_best.pt 后放入
```

### 6.2 告诉后端用这个权重

启动后端**之前**设环境变量（PowerShell）：

```powershell
$env:AI_YOLO_WEIGHTS = "yolov8n_feces_best.pt"
```

> 后端查找顺序：绝对路径 → 相对路径 → `models/weights/<文件名>` → Ultralytics 缓存目录。
> 所以只要文件放在 `backend/models/weights/` 下，环境变量填文件名即可。

想永久生效：`setx AI_YOLO_WEIGHTS "yolov8n_feces_best.pt"`（新开终端生效）。

### 6.3 重启后端验证

```powershell
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

触发一次照片分析，看返回结果里 `meta.detector`：
- `status: "ok"` 且 `num_detections > 0` → 微调权重生效 ✓
- `status: "unavailable"` → 权重没找到（但不会崩，自动降级用整图分析）

---

## 常见坑

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| `nvidia-smi` 找不到 / torch.cuda False | 运行时没切 GPU | 代码执行程序 → 更改运行时类型 → T4 GPU |
| 训练报 `dataset not found` | `data.yaml` 的 path 还是本地路径 | 回第 2.2 步重写 path，确认目录存在 |
| 显存 OOM（CUDA out of memory） | batch 太大 | 把 batch 改成 8 或 4 |
| Colab 中途断连 / 被回收 | 免费版时限 | 别关页面；训完立刻下 best.pt |
| 训练太慢（几小时不动） | 用了 CPU | 确认 GPU 开了（第 1 步 nvidia-smi 要有 T4） |
| 上传 zip 太慢 / 失败 | 浏览器直传不稳 | 改用 Google Drive：先传 Drive，Colab 里 `drive.mount` 后 `!cp` 过来 |

---

## 附：项目里的训练脚本说明（供参考，Colab 上可不用）

仓库 `data/scripts/05_train.py` 是项目预设的训练脚本，但它默认读取 `data/data.yaml`（指向 `data/images/train` 结构、类别名 `feces`），与本次 Roboflow 数据集的路径/类别名不一致。因此 Colab 上**直接用本指引第 4 步的自包含代码**即可，不依赖 05 脚本（两者训练参数完全一致）。等后续把真实猫砂盆照片整理进 `data/images/` 标准结构后，再用 05 脚本统一训练。
