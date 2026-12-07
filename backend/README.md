# 宠物猫粪便健康监测与预警系统 — 后端

基于 **FastAPI + SQLAlchemy 2 + Alembic** 的后端骨架，为硬件端、AI 分析模块、前端提供统一接口契约，支持三方并行开发。

> 接口契约的唯一事实源：[`API.md`](./API.md)。字段名/类型/状态枚举变更必须同步更新该文件。

---

## 1. 目录结构

```
backend/
├── API.md                  # 接口契约（硬件端/前端据此开发，勿随意改字段）
├── README.md
├── requirements.txt
├── .env.example            # 环境变量模板（复制为 .env 后修改）
├── alembic.ini             # 数据库迁移配置
├── migrations/             # Alembic 迁移脚本
│   ├── env.py
│   └── script.py.mako
├── app/
│   ├── main.py             # FastAPI 入口：CORS / 异常处理 / 路由挂载 / 启动建表
│   ├── core/               # 横切能力
│   │   ├── config.py       # 配置（pydantic-settings，.env 加载）
│   │   ├── database.py     # 引擎 / Session / Base / get_db 依赖
│   │   └── response.py     # 统一响应信封 + 业务异常 + 错误码
│   ├── models/             # 数据模型：device / analysis_record / alert / health_profile
│   ├── schemas/            # Pydantic 请求/响应 schema（与 API.md 对齐）
│   ├── services/           # 业务逻辑
│   │   ├── ai_analyzer.py  # ⭐ AI 分析钩子：analyze(image) —— 待接入真实模型
│   │   ├── analysis_service.py
│   │   └── alert_service.py
│   └── api/v1/             # 路由：upload / analysis / records / trend / alert
└── tests/                  # pytest 契约测试
```

---

## 2. 快速开始

### 2.1 环境要求
- Python 3.10+（开发使用 3.12）

### 2.2 创建虚拟环境并安装依赖
> Windows PowerShell 下无需激活 venv，直接调用 `.venv\Scripts\` 下的可执行文件即可，避免执行策略报错。

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

> 环境提示：如果 `python` 命令报“无法识别”或弹出应用商店，说明 PATH 里的 `python` 是 Windows Store 存根。请改用 `py -3` 或 Python 的完整路径，例如：
> ```powershell
> & "D:\新建文件夹\python.exe" -m venv .venv
> ```

### 2.3 配置环境变量
```powershell
Copy-Item .env.example .env
# 按需编辑 .env（默认 SQLite，开箱即用）
```

### 2.4 启动服务
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- 接口文档（Swagger）：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/health
- API 前缀：`/api`

> 首次启动会自动调用 `init_db()` 建表（SQLite 生成 `cat_health.db`）。生产环境请使用 Alembic 迁移（见第 6 节）。

---

## 3. 接口调用示例

> 所有响应统一为 `{code, message, data}`，`code=0` 为成功。下面示例假设服务运行在 `http://127.0.0.1:8000`。

### 3.1 上传图片（硬件端）
```powershell
curl.exe -X POST http://127.0.0.1:8000/api/upload `
  -F "file=@C:\path\to\cat.jpg" `
  -F "device_id=LITTER-001" `
  -F "timestamp=1765178400000" `
  -F "weight_g=42.5"
```
返回：
```json
{ "code": 0, "message": "ok",
  "data": { "analysis_id": "550e8400-...", "status": "pending", "device_id": "LITTER-001" } }
```

### 3.2 查询分析结果（前端轮询）
```powershell
curl.exe http://127.0.0.1:8000/api/analysis/550e8400-...
```
前端以返回的 `status`（`pending → processing → completed`）为单一事实源轮询，直到 `completed` 再读取 `health_score / has_blood / ...`。

### 3.3 历史记录
```powershell
curl.exe "http://127.0.0.1:8000/api/records?device_id=LITTER-001&page=1&page_size=20"
```

### 3.4 健康趋势（画图）
```powershell
curl.exe "http://127.0.0.1:8000/api/trend?device_id=LITTER-001&days=7"
```

### 3.5 告警查询 / 确认
```powershell
# 查询
curl.exe -X POST http://127.0.0.1:8000/api/alert `
  -H "Content-Type: application/json" `
  -d '{\"action\":\"list\",\"page\":1,\"page_size\":20}'

# 确认
curl.exe -X POST http://127.0.0.1:8000/api/alert `
  -H "Content-Type: application/json" `
  -d '{\"action\":\"confirm\",\"alert_id\":\"<alert_id>\"}'
```

---

## 4. 运行测试
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
测试覆盖：上传→详情全链路、字段契约、分页、趋势、告警查询/确认/重复确认冲突、404/400/422 错误码。

---

## 5. 接入 AI 分析模块（后续会话）

**钩子位置**：[`app/services/ai_analyzer.py`](./app/services/ai_analyzer.py)

当前为 mock 实现（随机生成指标），仅用于打通链路与前端联调。接入真实模型时：

1. 保留对外入口签名不变：
   ```python
   async def analyze(image_path: str) -> AnalysisResult
   ```
2. 在函数体内替换为真实管线：CV 模型提取视觉特征 → 多模态大模型生成 `health_score` 与 `advice`。
3. `AnalysisResult` 的返回字段即为落库字段来源，**不得删除/重命名**（前端已依赖）；可新增字段（向后兼容）。
4. `raw_features` 透传可序列化的原始特征（dict），供追溯与二次分析。
5. 失败时抛异常即可 —— 上层 `analysis_service.run_analysis_background` 会捕获并把记录置为 `failed` + `error_message`。

调用链：`POST /api/upload` → 入库 `pending` → 后台任务 `run_analysis_background` → `ai_analyzer.analyze` → 回写 `completed` + 生成告警。**上层 service / API 无需改动。**

---

## 6. 数据库迁移（Alembic）

```powershell
# 生成初始迁移（首次）
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "initial"

# 执行迁移
.\.venv\Scripts\python.exe -m alembic upgrade head

# 模型变更后生成新迁移
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "add xxx field"
```

> 开发环境 `init_db()` 已自动建表，迁移主要用于生产与模型版本管理。SQLite 迁移已启用 `render_as_batch` 以支持 ALTER 操作。

---

## 7. 切换到 MySQL
1. 安装驱动：`pip install pymysql cryptography`
2. 修改 `.env`：
   ```
   DB_TYPE=mysql
   DB_HOST=127.0.0.1
   DB_PORT=3306
   DB_USER=root
   DB_PASSWORD=your_pwd
   DB_NAME=cat_health
   ```
3. `alembic upgrade head` 建表，重启服务即可。代码层无需改动。

---

## 8. 字段稳定性约定
- 新增字段：向后兼容，可直接加。
- 删除/重命名字段：破坏性变更，须升级大版本（如 `/api/v2`）并提前通知硬件端与前端。
- 任何契约变更以 `API.md` 最新版为准。

---

## 9. 已知局限与后续优化

- **后台任务基于进程内 `BackgroundTasks`**：分析任务随服务进程生命周期存在，服务重启 / 进程被杀时，进行中的任务不会自动恢复。已做兜底：启动时将残留的 `processing` 记录重置为 `failed`，前端可据此提示重试。单设备 / 低并发场景可满足毕设需求；若需生产级可靠性，建议引入任务队列（Celery / RQ / Dramatiq）。
- **真实 AI 推理为 CPU/IO 密集**：`ai_analyzer.analyze` 当前在 `asyncio.run` 中执行，接入真实模型后建议把推理放到独立线程池或任务队列，避免阻塞事件循环与后台线程。
- **时区**：DB 存 UTC，对外出参与趋势按天聚合统一转东八区（Asia/Shanghai），实现集中在 `app/core/timezone.py`，勿在各处自行转换。
