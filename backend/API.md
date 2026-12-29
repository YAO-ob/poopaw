# 宠物猫粪便健康监测系统 — 后端 API 契约

> 版本：v1.5  ｜  基线日期：2026-12-29
> 本文件是硬件端、AI 分析模块、前端三方的**唯一接口事实源（single source of truth）**。
> 字段名、类型、状态枚举一旦变更，必须同步修改本文件并通知所有调用方。

---

## 0. 通用约定

### 0.1 Base URL
```
http://<host>:<port>/api
```
开发默认 `http://127.0.0.1:8000/api`。

### 0.2 统一响应结构（所有接口共用）
所有接口（除流式外）均返回统一信封：

```json
{
  "code": 0,
  "message": "ok",
  "data": { }
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| code | int | 业务码，`0` 表示成功，非 0 表示失败（见 0.4） |
| message | string | 可读提示，成功为 `"ok"` |
| data | object \| array \| null | 业务数据，失败时为 `null` |

> 下文每个接口“响应字段”表中的字段，均位于 `data` 内部。

### 0.3 时间与数值规范
- 时间戳入参：`timestamp`，**int64，Unix 毫秒**（硬件端友好）。
- 时间出参：统一 **ISO 8601 字符串**，东八区（Asia/Shanghai）带时区，如 `"2026-12-08T10:00:00+08:00"`。
- 日期出参：`"YYYY-MM-DD"`。
- 重量单位：克（`g`）。
- 频率单位：次 / 24 小时（`frequency`）。
- 健康分：整数 `0~100`，越高越健康。
- 布尔可空字段在分析未完成前为 `null`。

### 0.4 状态枚举
**分析状态 `status`**（`GET /api/analysis/{id}`、记录列表均使用）：

| 值 | 含义 | 前端表现 |
|----|------|----------|
| `pending` | 已入库，等待分析 | 排队中 |
| `processing` | AI 分析进行中 | 分析中 |
| `completed` | 分析完成，结果可读 | 展示结果 |
| `failed` | 分析失败 | 展示失败原因，可重试 |

**告警级别 `level`**：`info` / `warning` / `critical`。

**告警确认状态 `is_confirmed`**：`true` / `false`。

### 0.5 错误码（code 字段）
| code | HTTP | 含义 | 触发场景 |
|------|------|------|----------|
| 0 | 200 | 成功 | — |
| 40000 | 400 | 参数错误 | 必填缺失、格式非法（如时间戳越界） |
| 40400 | 404 | 资源不存在 | analysis_id / alert_id 不存在 |
| 40900 | 409 | 状态冲突 | 告警已确认、记录已终态 |
| 42200 | 422 | 请求体校验失败 | FastAPI/Pydantic 自动校验未通过 |
| 50000 | 500 | 服务器内部错误 | 未捕获异常 |
| 50300 | 503 | 服务暂不可用 | AI 分析模块未接入或下游不可用 |

失败响应示例：
```json
{ "code": 40400, "message": "analysis not found: xxx", "data": null }
```

---

## 1. POST /api/upload — 硬件端上传猫砂盆图片

硬件端采集到排便图片后调用，创建一条分析记录并触发异步分析。

### 请求
- **Content-Type**：`multipart/form-data`
- **方法**：POST

| 字段 | 位置 | 类型 | 必填 | 说明 |
|------|------|------|------|------|
| file | form | file | 是 | 猫砂盆图片，支持 jpg/png/webp，单文件 ≤ 10MB |
| device_id | form | string | 是 | 设备唯一编号，如 `"LITTER-001"` |
| timestamp | form | int64 | 是 | 采集时间，Unix 毫秒 |
| weight_g | form | float | 否 | 称重数据（克），未接秤则不传 |

### 响应 data
| 字段 | 类型 | 说明 |
|------|------|------|
| analysis_id | string | 本次分析唯一 ID（UUID4），用于后续查询 |
| status | string | 初始状态，固定 `"pending"` |
| device_id | string | 回传设备编号 |

响应示例：
```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "analysis_id": "550e8400-e29b-41d4-a716-446655440000",
    "status": "pending",
    "device_id": "LITTER-001"
  }
}
```

### 错误码
- `40000`：缺 file/device_id/timestamp、图片格式不支持、文件超限。
- `50000`：图片存储失败。
- `50300`：分析服务不可用（仍会入库，status=failed）。

### 说明
- 接口立即返回（异步），分析在后台进行。前端/硬件应使用返回的 `analysis_id` 轮询 `GET /api/analysis/{id}`，以 `status` 为单一事实源。

---

## 2. GET /api/analysis/{id} — 查询单次分析结果

### 请求
- **方法**：GET
- **路径参数**：`id`（string）= `analysis_id`

### 响应 data
| 字段 | 类型 | 说明 |
|------|------|------|
| analysis_id | string | 分析 ID |
| device_id | string | 设备编号 |
| status | string | `pending` / `processing` / `completed` / `failed` |
| captured_at | string | 采集时间（ISO8601） |
| weight_g | float \| null | 称重（克） |
| health_score | int \| null | 健康分 0~100 |
| has_blood | bool \| null | 是否带血 |
| has_mucus | bool \| null | 是否带粘液 |
| foreign_objects | object \| null | 异物识别结果（误食排查），结构见下 |
| color | string \| null | 颜色，如 `"brown"` / `"black"` / `"red"` |
| shape | string \| null | 性状，如 `"normal"` / `"soft"` / `"liquid"` |
| frequency | float \| null | 近 24h 排便次数（次/24h） |
| advice | string \| null | 健康建议文案 |
| raw_features | object \| null | AI 原始特征（结构化，供追溯/二次分析） |
| error_message | string \| null | 失败原因（status=failed 时） |
| created_at | string | 入库时间（ISO8601） |

> `raw_features` 结构由 AI 模块定义，后端只做透传与持久化，不约束其内部字段（但必须是可序列化 JSON object）。
>
> `foreign_objects` 结构：`{ "detected": bool, "items": string[], "confidence": float }`。`detected=false` 时 `items=[]`；VLM 不可用 / 未返回时为 `null`。列表摘要（`/api/records`）也透传该字段，便于前端在历史列表标记异物。

响应示例（completed）：
```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "analysis_id": "550e8400-e29b-41d4-a716-446655440000",
    "device_id": "LITTER-001",
    "status": "completed",
    "captured_at": "2026-12-08T10:00:00+08:00",
    "weight_g": 42.5,
    "health_score": 72,
    "has_blood": false,
    "has_mucus": false,
    "foreign_objects": { "detected": true, "items": ["疑似线绳"], "confidence": 0.82 },
    "color": "brown",
    "shape": "soft",
    "frequency": 1.0,
    "advice": "粪便偏软，且疑似混有线绳，请留意猫咪是否误食，持续请就医。",
    "raw_features": { "color_rgb": [139, 90, 43], "bbox": [10, 20, 100, 200], "confidence": 0.91 },
    "error_message": null,
    "created_at": "2026-12-08T10:00:03+08:00"
  }
}
```

### 错误码
- `40400`：`analysis_id` 不存在。
- `40000`：ID 格式非法。

---

## 3. GET /api/records — 分页查询历史记录

### 请求
- **方法**：GET
- **Query 参数**：

| 字段 | 类型 | 必填 | 默认 | 说明 |
|------|------|------|------|------|
| device_id | string | 否 | — | 按设备过滤 |
| status | string | 否 | — | 按状态过滤 |
| has_blood | bool | 否 | — | 仅看带血/不带血 |
| start_time | string | 否 | — | 起始时间（ISO8601），含 |
| end_time | string | 否 | — | 结束时间（ISO8601），不含 |
| page | int | 否 | 1 | 页码，从 1 开始 |
| page_size | int | 否 | 20 | 每页条数，最大 100 |

### 响应 data
| 字段 | 类型 | 说明 |
|------|------|------|
| items | array | 记录列表（见下） |
| total | int | 命中总数 |
| page | int | 当前页 |
| page_size | int | 每页条数 |

`items[]` 元素字段（摘要，不含 advice/raw_features）：

| 字段 | 类型 |
|------|------|
| analysis_id | string |
| device_id | string |
| captured_at | string |
| status | string |
| health_score | int \| null |
| has_blood | bool \| null |
| has_mucus | bool \| null |
| color | string \| null |
| shape | string \| null |
| foreign_objects | object \| null |

### 错误码
- `40000`：page/page_size 非法、时间区间非法。

---

## 4. GET /api/trend — 健康趋势数据（前端画图用）

### 请求
- **方法**：GET
- **Query 参数**：

| 字段 | 类型 | 必填 | 默认 | 说明 |
|------|------|------|------|------|
| device_id | string | 是 | — | 设备编号 |
| days | int | 否 | 7 | 统计天数，最大 30 |

### 响应 data
| 字段 | 类型 | 说明 |
|------|------|------|
| device_id | string | 设备编号 |
| days | int | 实际统计天数 |
| points | array | 按天聚合的数据点（见下） |
| summary | object | 汇总指标 |

`points[]` 元素字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| date | string | `"YYYY-MM-DD"`（东八区自然日） |
| count | int | 当日分析次数 |
| avg_score | float \| null | 当日平均健康分 |
| has_blood_count | int | 当日带血次数 |
| has_mucus_count | int | 当日带粘液次数 |
| foreign_objects_count | int | 当日识别到异物的次数 |
| frequency | float \| null | 当日频率（次/24h，=count） |

`summary` 字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| avg_score | float \| null | 窗口内平均健康分 |
| abnormal_count | int | 窗口内异常次数（带血或带粘液） |
| min_score | int \| null | 窗口内最低健康分 |
| trend_direction | string | `"up"` / `"down"` / `"flat"` |

### 错误码
- `40000`：缺 device_id、days 越界。

---

## 5. POST /api/alert — 异常告警查询 / 确认

统一入口，通过 `action` 区分查询与确认。

### 请求
- **Content-Type**：`application/json`
- **方法**：POST
- **Body**：

```json
{ "action": "list", ... }   // 或 { "action": "confirm", ... }
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| action | string | 是 | `"list"` 查询 或 `"confirm"` 确认 |

#### action = list 额外字段
| 字段 | 类型 | 必填 | 默认 | 说明 |
|------|------|------|------|------|
| device_id | string | 否 | — | 按设备过滤 |
| level | string | 否 | — | 按级别过滤 |
| is_confirmed | bool | 否 | — | 按确认状态过滤 |
| page | int | 否 | 1 | 页码 |
| page_size | int | 否 | 20 | 每页条数，最大 100 |

#### action = confirm 额外字段
| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| alert_id | string | 是 | 要确认的告警 ID |

### 响应 data

#### action = list
| 字段 | 类型 | 说明 |
|------|------|------|
| items | array | 告警列表 |
| total | int | 命中总数 |
| page | int | 当前页 |
| page_size | int | 每页条数 |

`items[]` 元素字段：

| 字段 | 类型 |
|------|------|
| alert_id | string |
| analysis_id | string \| null |
| device_id | string |
| type | string |
| level | string |
| message | string |
| is_confirmed | bool |
| confirmed_at | string \| null |
| created_at | string |

#### action = confirm
| 字段 | 类型 | 说明 |
|------|------|------|
| alert_id | string |
| is_confirmed | bool | 确认后为 `true` |
| confirmed_at | string | 确认时间（ISO8601） |

### 错误码
- `42200`：action 非法 / 缺 alert_id（Pydantic 请求体校验失败）。
- `40400`：alert_id 不存在。
- `40900`：该告警已确认。

---

## 6. POST /api/chat — AI 健康助手对话（流式 / 非流式）

用户向猫健康助手提问，助手基于**内置知识库（RAG 检索）**与（可选）指定设备的**近期检测记录摘要**生成中文回答。支持流式逐字输出；未配置大模型密钥或调用失败时自动降级为基于知识库的规则回答，**接口始终返回 HTTP 200，不抛 4xx/5xx**。

### 请求
- **Content-Type**：`application/json`
- **方法**：POST
- **Body**：

| 字段 | 类型 | 必填 | 默认 | 说明 |
|------|------|------|------|------|
| question | string | 是 | — | 用户问题，长度 1~1000 |
| device_id | string | 否 | — | 关联设备编号；传入则带上该设备近 7 天检测摘要辅助回答 |
| stream | bool | 否 | false | `true`=流式 SSE 逐字返回；`false`=一次性返回完整回答 |
| history | array | 否 | [] | 多轮上下文，元素结构 `{ "role": "user"\|"assistant", "content": string }`，最多 20 条 |

请求示例：
```json
{
  "question": "我家猫今天拉了点软便，要紧吗？",
  "device_id": "LITTER-001",
  "stream": true,
  "history": [
    { "role": "user", "content": "我家猫最近食欲不太好" },
    { "role": "assistant", "content": "食欲下降可能有多种原因……" }
  ]
}
```

### 非流式响应（`stream=false`）
使用统一信封，`data` 字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| reply | string | 助手回答全文 |
| sources | array | 引用的知识库条目，元素 `{ "id": string, "title": string, "score": float }`，无命中时为 `[]` |
| mode | string | `"llm"` 走大模型生成；`"degraded"` 走规则降级 |
| reason | string \| null | `mode=degraded` 时的原因，如 `no_api_key` / `llm_error`；`mode=llm` 时为 `null` |
| latency_ms | int | 本次耗时（毫秒） |

非流式响应示例：
```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "reply": "先别太担心……",
    "sources": [
      { "id": "soft", "title": "软便", "score": 0.72 }
    ],
    "mode": "llm",
    "reason": null,
    "latency_ms": 1842
  }
}
```

### 流式响应（`stream=true`）
- **Content-Type**：`text/event-stream`
- 每条事件为一行 `data: <json>\n\n`（标准 SSE 帧），事件类型由 JSON 的 `type` 字段区分，前端按 `type` 分支处理：

| type | 字段 | 说明 |
|------|------|------|
| `start` | `sources`（array）、`mode`（string）、`reason`（string\|null） | 流开始，先推送引用来源与本次模式 |
| `delta` | `text`（string） | 增量文本片段，前端累加到回答区 |
| `done` | `reply`（string）、`mode`（string）、`reason`（string\|null） | 流结束，`reply` 为完整回答（前端以此为准兜底） |
| `error` | `reason`（string） | 中途异常提示（随后仍会跟 `done`，前端无需据此中断，用 `done.reply` 展示即可） |

流式事件序列示例：
```
data: {"type":"start","sources":[{"id":"soft","title":"软便","score":0.72}],"mode":"llm","reason":null}

data: {"type":"delta","text":"先别"}

data: {"type":"delta","text":"太担心"}

data: {"type":"done","reply":"先别太担心……","mode":"llm","reason":null}

```

### 降级说明
- 未配置 `VLM_API_KEY`、模型调用失败 / 超时、流中途断开 → `mode="degraded"`，仍返回基于知识库的回答。
- 流式降级时，`start` 事件的 `mode` 即为 `"degraded"`，随后照常推送 `delta` + `done`，前端渲染逻辑无需分支区分。
- 任何情况下 HTTP 状态码均为 `200`，前端只看 `mode` / `done` 字段，不要把业务降级误判为请求失败。

### 错误码
- `42200`：`question` 为空或超长、`history` 元素 role 非法（Pydantic 请求体校验）。
- `50000`：未捕获异常（极少，降级链已覆盖绝大多数情况）。

---

## 7. 养猫日记接口（/api/diary）

用户手动记录猫咪日常情况（文字、心情标签、健康评分、备注、照片），可关联到具体设备。数据持久化在后端，支持时间线展示。

### 7.1 数据模型 `DiaryOut`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | int | 日记 ID（主键） |
| device_id | string \| null | 关联设备编号，可空 |
| diary_date | string | 日记日期，`YYYY-MM-DD`，默认今天 |
| mood | string \| null | 心情/状态标签（前端可给预设：good/normal/bad 等，也可自由填） |
| content | string | 日记正文 |
| health_score | int \| null | 手动健康评分 0-100 |
| note | string \| null | 备注 |
| image_url | string \| null | 照片相对 URL，如 `/uploads/diary/xxx.jpg`，前端拼接后端地址访问 |
| created_at | string | 创建时间（ISO8601） |
| updated_at | string | 更新时间（ISO8601） |

### 7.2 POST /api/diary —— 新建日记
- Body：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| content | string | 是 | 正文，1~5000 字 |
| diary_date | string | 否 | `YYYY-MM-DD`，默认今天 |
| device_id | string | 否 | 关联设备 |
| mood | string | 否 | 心情标签，≤32 字 |
| health_score | int | 否 | 0~100 |
| note | string | 否 | 备注，≤2000 字 |
| image_url | string | 否 | 先调 7.6 上传拿到 URL 再填入 |

- 响应 `data`：`DiaryOut`

### 7.3 GET /api/diary —— 日记列表（分页 + 筛选）
- Query：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| device_id | string | 否 | 按设备筛选 |
| start_date | string | 否 | 起始日期 `YYYY-MM-DD` |
| end_date | string | 否 | 结束日期 `YYYY-MM-DD` |
| page | int | 否 | 默认 1 |
| page_size | int | 否 | 默认 20，最大 100 |

- 响应 `data`：`{ "items": [DiaryOut], "total": int, "page": int, "page_size": int }`，按日期倒序。

### 7.4 GET /api/diary/{diary_id} —— 单条详情
- 响应 `data`：`DiaryOut`；不存在返回 `40400`。

### 7.5 PUT /api/diary/{diary_id} —— 更新日记
- Body：同 7.2，所有字段可选（只传要改的）；不存在返回 `40400`。
- 响应 `data`：更新后的 `DiaryOut`。

### 7.6 DELETE /api/diary/{diary_id} —— 删除日记
- 响应 `data`：`{ "id": int, "deleted": true }`；不存在返回 `40400`。

### 7.7 POST /api/diary/upload —— 上传日记照片
- **Content-Type**：`multipart/form-data`
- 表单字段：`file`（图片，支持 jpg/png/webp，≤10MB）
- 响应 `data`：`{ "image_url": "/uploads/diary/xxx.jpg" }`
- 拿到 `image_url` 后填入新建/更新日记的 `image_url` 字段；前端用「后端地址 + image_url」展示图片。

### 错误码（日记）
- `42200`：请求体校验失败（正文为空/超长、评分越界等）。
- `40400`：日记不存在。
- `40000`：图片类型不支持 / 文件为空 / 超大。

---

## 8. 猫咪档案接口（/api/cats）

每只猫一条档案，关联一个 `device_id`（一猫一盆假设）。切换当前猫 = 切换其 `device_id`，全系统（记录/趋势/告警/日记/聊天）据此过滤。档案信息也会拼进 AI 助手的 prompt，让回答更有针对性。

### 8.1 数据模型 `CatOut`

| 字段 | 类型 | 说明 |
|------|------|------|
| cat_id | string | 档案 ID（后端生成，前端不传） |
| cat_name | string | 猫咪名字 |
| device_id | string \| null | 关联设备编号，可空（一猫一盆） |
| age_months | int \| null | 月龄 |
| gender | string \| null | 性别：`male` / `female` / `unknown` |
| breed | string \| null | 品种 |
| baseline_color | string \| null | 基线粪便颜色（正常色参考） |
| baseline_shape | string \| null | 基线粪便性状 |
| baseline_weight_g | int \| null | 基线单次体重（克） |
| notes | string \| null | 备注 |
| avatar_url | string \| null | 头像相对 URL，如 `/uploads/cats/xxx.jpg`；空则前端用默认头像 |
| created_at | string | 创建时间（ISO8601） |
| updated_at | string | 更新时间（ISO8601） |

### 8.2 POST /api/cats —— 新建档案
- Body：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| cat_name | string | 是 | 名字，1~32 字 |
| device_id | string | 否 | 关联设备 |
| age_months | int | 否 | ≥0 |
| gender | string | 否 | male/female/unknown |
| breed | string | 否 | ≤32 字 |
| baseline_color | string | 否 | ≤16 字 |
| baseline_shape | string | 否 | ≤16 字 |
| baseline_weight_g | int | 否 | ≥0 |
| notes | string | 否 | ≤1000 字 |
| avatar_url | string | 否 | 先调 8.7 上传拿到 URL 再填入 |

- `cat_id` 由后端生成，响应 `data`：`CatOut`。

### 8.3 GET /api/cats —— 档案列表
- Query：`device_id`（可选，按设备过滤）。
- 响应 `data`：`CatOut[]`（按创建时间倒序）。不分页，通常数量少。

### 8.4 GET /api/cats/{cat_id} —— 单条详情
- 响应 `data`：`CatOut`；不存在返回 `40400`。

### 8.5 PUT /api/cats/{cat_id} —— 更新档案
- Body：同 8.2，所有字段可选（只传要改的）；不存在返回 `40400`。
- 响应 `data`：更新后的 `CatOut`。

### 8.6 DELETE /api/cats/{cat_id} —— 删除档案
- 响应 `data`：`{ "cat_id": string, "deleted": true }`；不存在返回 `40400`。
- 注意：删除档案不影响已产生的检测记录/日记（它们按 device_id 存）。

### 8.7 POST /api/cats/avatar —— 上传猫咪头像
- **Content-Type**：`multipart/form-data`
- 表单字段：`file`（图片，支持 jpg/png/webp，≤10MB）
- 响应 `data`：`{ "avatar_url": "/uploads/cats/xxx.jpg" }`
- 拿到 `avatar_url` 后填入新建/更新档案的 `avatar_url` 字段；前端用「后端地址 + avatar_url」展示。

### 8.8 GET /api/cats/by-device/{device_id} —— 按设备查档案
- 用于：切换到某设备时取该猫档案（含基线，供趋势图画参考线）；AI 助手内部也用此关联档案。
- 响应 `data`：`CatOut` 或 `null`（该设备暂无档案时返回 `data: null`，HTTP 仍 200，**不是错误**）。

### 错误码（档案）
- `42200`：请求体校验失败（名字为空/超长、月龄越界等）。
- `40400`：档案不存在。
- `40000`：图片类型不支持 / 文件为空 / 超大。

---

## 9. 字段稳定性承诺（变更管理）
1. 新增字段：**向后兼容**，可直接添加（调用方忽略未知字段）。
2. 删除/重命名字段：**破坏性变更**，必须升级大版本（如 `/api/v2/...`）并提前通知。
3. 枚举新增取值：向后兼容（调用方需兜底未知值），但需在本文件登记。
4. 任何契约变更以本文件最新版本为准，提交时同步更新顶部版本号与基线日期。

---

## 10. VLM 运行时配置（/api/settings/vlm）

允许前端在页面上填写 VLM（多模态图像分析与纯文本对话共用同一套）的 API Key、Base URL、模型名，保存后**立即生效**，无需改 `.env`、无需重启后端。环境变量仍作为 fallback。

配置优先级：**运行时配置**（`backend/vlm_runtime.json`，已加入 `.gitignore`，含密钥绝不入库）> **环境变量**（`VLM_API_KEY` / `VLM_API_BASE` / `VLM_MODEL`）> 内置默认值。

### 10.1 配置视图对象（公开，不含明文 key）

```jsonc
{
  "configured": true,                       // api_key 是否非空（runtime 或 env 任一）
  "source": "runtime",                      // key 来源：runtime / env / none
  "api_base": "https://api.openai.com/v1",
  "model": "gpt-4o",
  "api_key_masked": "sk-a***xyz"            // 已配置则脱敏；未配置为 null
}
```

- `source`：运行时配置了 key → `"runtime"`；否则环境变量有 key → `"env"`；都没有 → `"none"`。
- `api_key_masked`：key 长度 ≥ 8 时返回「前 4 位 + `***` + 后 4 位」；不足 8 位全打码（`*` × 长度）；未配置为 `null`。
- 🔒 安全：本模块任何接口响应**绝不返回明文 `api_key`**。

### 10.2 GET /api/settings/vlm — 查询当前配置（脱敏）

- 响应 `data`：10.1 的配置视图。

### 10.3 POST /api/settings/vlm — 保存运行时配置

- 请求 body：`{ "api_base"?: str, "api_key"?: str, "model"?: str }`，均可选，**只传要改的字段**。
- 字段语义：
  - 字段**缺失或为 null** → 保留原值，不修改。
  - 字段传**空串 `""`** → 清除该字段（回退到环境变量 / 默认值）。
  - 字段传非空字符串 → 覆盖为该值。
- 行为：读现有 `vlm_runtime.json` → 用传入字段按上述语义合并 → 写回文件。保存后**下次 `get_vlm_config()` 调用即生效**（分析管线与对话 agent 均自动走新配置，无需重启）。
- 响应 `data`：保存后的 10.1 配置视图。

### 10.4 POST /api/settings/vlm/test — 测试连通性（不保存）

- 请求 body：同 10.3（字段可选）；未传的字段用「当前已保存配置 ∪ 环境变量」解析后的有效值。
- 行为：用解析后的配置发一条最小 chat 请求（`messages=[{"role":"user","content":"hi"}]`，`max_tokens=5`）验证连通性与鉴权。**不写入任何配置，纯测试**。
- 响应 `data`：`{ "ok": bool, "model": str, "latency_ms": int, "error": str | null }`。
  - 无 key 时：`ok=false`，`error="no_api_key"`。
  - 调用失败时：`ok=false`，`error` 为异常类型与信息（截断到 300 字符）。
  - 成功时：`ok=true`，`error=null`，`latency_ms` 为本次请求耗时。
- 该接口失败也返回 **HTTP 200**（结果体现在 `data.ok` / `data.error`），不是错误。

### 错误码（配置）
- `42200`：请求体校验失败。

---

## 11. 设备 WiFi 配置（/api/settings/wifi）

> **能力边界**：本节接口由后端经局域网（mDNS 发现 ESP32）代理到设备的本地配置接口，**仅在设备已联网时可用**。
> 设备离线（首次使用、换到当前连不上的 WiFi、WiFi 密码错误）时，后端无法访问设备；此时请让手机连接设备热点 `Poopaw-Setup`（开放热点，无密码），浏览器打开 `http://192.168.4.1`，使用设备自带的本地配网页完成配网。两种方式最终都把 SSID/密码写入设备的 NVS（Preferences 命名空间 `poopaw-wifi`）。
>
> 设备发现：固件联网后在 mDNS 注册 `_poopaw-device._tcp.local.`（端口 80，TXT `device=LITTER-001`）。后端需与设备处于同一局域网。

### 11.1 GET /api/settings/wifi — 查询设备 WiFi 状态

- **Query**：`device_id`（string，可选；不传则取局域网内发现的第一个设备）
- **响应 data**：

| 字段 | 类型 | 说明 |
|------|------|------|
| online | bool | 后端是否发现设备并能访问其配置服务 |
| device_id | string \| null | 设备编号（在线时由设备返回；离线时回显请求值或 null） |
| mode | string \| null | 设备当前模式：`sta`（正常联网）/ `ap`（配网热点）；离线为 null |
| connected | bool | 设备当前是否已连上 WiFi（仅在线时返回） |
| ssid | string \| null | 当前连接的 WiFi 名称（仅在线时返回） |
| rssi | int \| null | 当前信号强度 dBm（仅在线时返回） |
| ip | string \| null | 设备局域网 IP（仅在线时返回） |
| saved | bool | 设备 NVS 中是否已保存过网页/监测页设置的 WiFi（仅在线时返回） |

- 设备离线时**不是错误**：HTTP 200，`code=0`，`data.online=false`。响应绝不包含 WiFi 密码。
- 设备在线示例：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "online": true,
    "device_id": "LITTER-001",
    "mode": "sta",
    "connected": true,
    "ssid": "LIU",
    "rssi": -52,
    "ip": "192.168.32.217",
    "saved": false
  }
}
```

### 11.2 POST /api/settings/wifi/scan — 扫描设备周围 WiFi

- **Query**：`device_id`（可选）
- **Body**：无
- **响应 data**：

```json
{
  "networks": [
    { "ssid": "LIU", "rssi": -52, "secure": true },
    { "ssid": "湘缘养生馆", "rssi": -84, "secure": true }
  ]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| networks[].ssid | string | WiFi 名称（UTF-8 原样，中文/emoji 不转码）；已过滤隐藏网络并对同名 AP 去重 |
| networks[].rssi | int | 信号强度 dBm，按从强到弱排序 |
| networks[].secure | bool | 是否加密（非开放网络为 true） |

- 设备扫描为阻塞操作，STA 模式下设备会短暂离网重连，整个请求通常需要约 8–10 秒；后端超时 20 秒。
- **错误码**：`50300` 设备离线/扫描无响应；`40000` 设备返回错误。

### 11.3 POST /api/settings/wifi — 保存 WiFi 到设备

- **Content-Type**：`application/json`
- **Body**：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| ssid | string | 是 | WiFi 名称；UTF-8 编码后 1–32 字节 |
| password | string | 否 | WiFi 密码；开放网络留空；非空时为 8–63 位，或 64 位十六进制 |
| device_id | string | 否 | 指定设备编号；不传则自动发现局域网内的设备 |

- **行为**：后端校验 → 转发给设备 → 设备写入 NVS → 设备返回成功响应后延迟约 1.5 秒自动重启，并尝试连接新 WiFi。保存成功后旧连接会中断，设备重新上线通常需要 10–40 秒（含启动与 NTP 同步）。
- **响应 data**：

```json
{ "message": "配置已保存，正在重启连接" }
```

- 密码只从请求体透传给设备，不写入后端数据库/日志，响应不回显。
- **错误码**：`40000` 参数校验失败或设备拒绝（如 SSID 为空/超长、密码长度不合法）；`50300` 设备离线/不可达；`42200` 请求体字段类型错误。
- 若设备因新 WiFi 不可用而重启后进入配网模式，请使用 `Poopaw-Setup` 本地页面（见本节开头的能力边界）。

### 11.4 安全说明

- 本节接口与设备本地配置接口均未做登录鉴权，适用于可信局域网/毕设演示场景；请勿将设备配置端口暴露到公网。
- WiFi 密码在设备 NVS（Preferences）中为明文存储，配网热点 `Poopaw-Setup` 为开放热点（无密码），仅建议在本地配网时短时使用。
