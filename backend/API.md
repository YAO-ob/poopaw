# 宠物猫粪便健康监测系统 — 后端 API 契约

> 版本：v1.0  ｜  基线日期：2026-12-08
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
| color | string \| null | 颜色，如 `"brown"` / `"black"` / `"red"` |
| shape | string \| null | 性状，如 `"normal"` / `"soft"` / `"liquid"` |
| frequency | float \| null | 近 24h 排便次数（次/24h） |
| advice | string \| null | 健康建议文案 |
| raw_features | object \| null | AI 原始特征（结构化，供追溯/二次分析） |
| error_message | string \| null | 失败原因（status=failed 时） |
| created_at | string | 入库时间（ISO8601） |

> `raw_features` 结构由 AI 模块定义，后端只做透传与持久化，不约束其内部字段（但必须是可序列化 JSON object）。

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
    "has_mucus": true,
    "color": "brown",
    "shape": "soft",
    "frequency": 1.0,
    "advice": "粪便偏软且带粘液，建议观察 24 小时，若持续请就医。",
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

## 6. 字段稳定性承诺（变更管理）
1. 新增字段：**向后兼容**，可直接添加（调用方忽略未知字段）。
2. 删除/重命名字段：**破坏性变更**，必须升级大版本（如 `/api/v2/...`）并提前通知。
3. 枚举新增取值：向后兼容（调用方需兜底未知值），但需在本文件登记。
4. 任何契约变更以本文件最新版本为准，提交时同步更新顶部版本号与基线日期。
