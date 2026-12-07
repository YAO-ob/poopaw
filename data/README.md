# 数据集准备说明 —— 猫粪便检测（YOLOv8）

本目录 `data/` 仅用于准备 YOLO 粪便检测模型的数据集，**不涉及后端或其他代码**，
可与其他会话并行开发而不冲突。

第一阶段目标：**只做「粪便区域检测」（单类 `feces`）**，先保证检测可用，
暂不追求健康/软便/便血等细分类（细分类留到检测模型跑通之后）。

---

## 1. 目录结构

```
data/
├── README.md                  # 本文件
├── data.yaml                  # YOLO 数据集配置（由 04 脚本生成绝对路径）
├── raw/                       # 【你放】真实猫砂盆照片（手机/摄像头拍的，几十张）
├── external/                  # 公开数据集下载/解压到此
│   ├── scatspotter/           #   ScatSpotter 子集
│   └── roboflow_poop/         #   Roboflow 粪便数据集（手动下载）
├── auto_labels/               # VLM 初标结果
│   ├── <stem>.json            #   完整中间结果（框/颜色/形状/置信度/尺寸）
│   └── yolo/<stem>.txt        #   预标注 YOLO 标签（供 LabelImg 加载修改）
├── labels/                    # 【LabelImg 修正后保存到这】人工最终标签（扁平）
│   ├── train/ val/ test/      #   由 04 脚本自动复制拆分
├── images/                    # 由 04 脚本自动复制的图片
│   ├── train/ val/ test/
├── augmented/                 # （可选）离线增强输出
├── prompts/vlm_annotate.txt   # VLM 标注提示词
├── runs/                      # 训练输出（权重/曲线/指标），由 05 生成
└── scripts/                   # 全部工具脚本（见第 4 节）
```

---

## 2. 数据来源与许可（论文需注明）

| 来源 | 说明 | 许可 | 链接 |
| --- | --- | --- | --- |
| 真实样本 | 你姐姐家猫砂盆照片，放 `data/raw/` | 自有 | — |
| ScatSpotter（原 shitspotter） | 9000+ 张粪便图 + 6000+ 标注，狗粪便但形态可迁移到猫 | CC BY 4.0（需署名） | https://huggingface.co/datasets/Erotemic/scatspotter |
| Roboflow Universe `poop_y` | 粪便检测数据集，YOLO 格式 | CC BY 4.0 | https://universe.roboflow.com/school-w7cce/poop_y |
| Roboflow Universe `Pet Waste Detect` / `cat dog poop` | 同类粪便检测数据集 | 多为 CC BY 4.0（以各数据集页面为准） | https://universe.roboflow.com 搜索 |

> 公开数据主要用来**增加粪便外观多样性、缓解样本少**；模型真正泛化到家庭猫砂盆，
> 靠的是 `data/raw/` 的真实样本 + 数据增强。异常样本（软便/便血）采集不到没关系，
> 第一阶段只检测「有没有粪便、在哪」，不判健康类别。

---

## 3. 标注方案：VLM 初标 → 人工校验

**流程（可执行）：**

1. **VLM 打初标**（脚本自动）
   ```powershell
   $env:VLM_API_KEY="你的密钥"
   $env:VLM_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"  # 通义示例
   $env:VLM_MODEL="qwen-vl-plus"
   python data/scripts/02_vlm_autolabel.py
   ```
   支持任意 OpenAI 兼容多模态接口（通义千问 VL / 豆包 / GLM-4V / Ollama 等），
   通过 `VLM_BASE_URL` / `VLM_MODEL` 切换。脚本对 `raw/` + `external/` 每张图输出：
   - `auto_labels/<stem>.json`：框坐标（归一化）、类别、颜色、形状、置信度
   - `auto_labels/yolo/<stem>.txt`：预标注的 YOLO 标签（LabelImg 可直接加载）
   - 可断点续跑；失败记录在 `auto_labels/fail.log`。

2. **人工校验修正**（LabelImg，轻量本地工具）
   - 安装：`pip install labelImg`，运行 `labelImg`
   - 打开图片目录：`data/raw` 和 `data/external`（可一次选一个）
   - 标签格式切换为 **YOLO**（工具栏按钮）
   - 「Open」→ 加载预标注：`auto_labels/yolo/<stem>.txt` 会自动显示在图上
   - 检查/拖动/缩放/删除/新增框 → **保存到 `data/labels/`**（同名 `.txt`）
   - 类别先统一用 `feces`

   > 备选工具：**Label Studio**（`pip install label-studio`，支持团队协作、
   > Web 界面、预标注导入），适合后续多人标注时切换。

3. **（可选）记录 AI vs 人工一致率** → 见第 6 节，作为论文实验数据。

---

## 4. 脚本使用顺序

```powershell
# 0. （可选）下载公开数据集子集（网络失败会提示手动下载路径）
python data/scripts/01_download_external.py --limit 300

# 1. VLM 初标
python data/scripts/02_vlm_autolabel.py

# 2. 【人工】用 LabelImg 修正，保存到 data/labels/

# 3. 划分 train/val/test 并生成 data.yaml（按来源分层，保证 val/test 含真实样本）
python data/scripts/04_split_dataset.py

# 4. 增强训练集（旋转/翻转/亮度/模糊，标签坐标同步变换）
python data/scripts/03_augment.py --copies 3

# 5. 训练 + 评估 mAP
python data/scripts/05_train.py
```

---

## 5. 训练命令与参数建议

环境依赖（建议单独建环境，不要污染后端 .venv）：
```powershell
python -m venv data/.venv
.\data\.venv\Scripts\Activate.ps1
pip install ultralytics pillow huggingface_hub
```

训练（小数据集、单类、家庭场景的推荐参数，已写在 `05_train.py` 里）：

| 参数 | 建议值 | 说明 |
| --- | --- | --- |
| 模型 | `yolov8n.pt` | 轻量优先；精度不够换 `yolov8s.pt` |
| imgsz | 640 | 标准输入尺寸 |
| epochs | 150 | 配合 `patience=20` 早停，通常 60~100 收敛 |
| batch | 16 | 有 GPU；无 GPU 降到 8 或用 Colab |
| device | 自动 | 脚本自动选 CUDA，否则 CPU（CPU 仅调试） |
| 增强 | 内置 + 离线 | YOLOv8 自带 mosaic/hsv；另跑 03 扩充样本量 |

```powershell
python data/scripts/05_train.py                      # 默认参数
python data/scripts/05_train.py --quick              # 冒烟：epochs=10, imgsz=320
python data/scripts/05_train.py --model yolov8s.pt --epochs 200 --batch 8
```

**评估 mAP**：训练结束后脚本自动在 `val` / `test` 上跑 `model.val()`，输出
`mAP50`、`mAP50-95`、Precision、Recall，保存到：
- `data/runs/<name>/eval_metrics.json`
- `data/runs/<name>/results.png`（训练曲线）
- `data/runs/<name>/weights/best.pt`（最佳权重）

若训练时数据量极小（<50 张），建议先只跑 `--quick` 验证链路，再逐步加数据。

---

## 6. 记录「AI 辅助标注 vs 人工标注」一致率（论文实验数据）

人工修正完成后，运行：
```powershell
python data/scripts/06_label_consistency.py
```
自动生成：
- `data/consistency_report.md`：汇总表 + 逐图明细 + 可直接改写进论文的结论段落
- `data/consistency_report.json`：原始数据

报告包含的指标（IoU≥0.5 匹配）：

| 指标 | 含义 |
| --- | --- |
| Precision / Recall / F1 | VLM 初标框相对人工标注的框级匹配率 |
| 匹配框平均 IoU | 框位置准确度 |
| VLM 漏检率 | 人工新增框 / 人工总框（VLM 没检出的比例） |
| VLM 误检率 | 人工删除框 / VLM 总框（VLM 误报的比例） |
| 框调整率 | 匹配但 IoU<0.85 的框 / 匹配框（被人工微调的比例） |
| 完全一致图片占比 | 框数相同且全部 IoU≥0.85 的图片比例 |

这些数字可直接作为论文「VLM 辅助标注有效性」章节的实验结果。

---

## 7. 后续扩展（检测跑通后再做，不在本阶段）

- 细分类：`common.py` 里 `CLASS_NAMES` 改为 `['feces','soft','blood','constipation']`，
  重新标注（VLM 的 `color`/`shape` 字段可辅助分类），重训。
- 合成异常样本：对健康粪便图做颜色迁移（偏红/偏黄）生成「伪便血/软便」样本，
  需人工确认不引入伪特征。
- 主动学习：用模型在 `raw/` 未标注图上预测，人工只复核低置信样本，加速标注闭环。
