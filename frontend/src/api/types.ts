/**
 * 前端类型定义 —— 严格对齐 backend/API.md，字段名/类型不得自创或遗漏。
 * 后端使用 snake_case，前端直接沿用，避免映射出错。
 */

/** 统一响应信封：{ code, message, data } */
export interface ApiEnvelope<T> {
  code: number
  message: string
  data: T
}

/** 分析状态枚举 */
export type AnalysisStatus = 'pending' | 'processing' | 'completed' | 'failed'

/** 告警级别枚举 */
export type AlertLevel = 'info' | 'warning' | 'critical'

/** 趋势方向枚举 */
export type TrendDirection = 'up' | 'down' | 'flat'

// ---------- 1. POST /api/upload ----------
export interface UploadResult {
  analysis_id: string
  status: string
  device_id: string
}

export interface UploadParams {
  file: File
  device_id: string
  /** Unix 毫秒 */
  timestamp: number
  /** 克，可选 */
  weight_g?: number
}

/** 异物识别结果：GET /api/analysis/{id} 与 GET /api/records 顶层字段。
 *  老记录 / 降级分析时为 null；detected=false 时 items 通常为空数组。 */
export interface ForeignObjects {
  detected: boolean
  items: string[]
  confidence: number | null
}

// ---------- 2. GET /api/analysis/{id} ----------
export interface AnalysisDetail {
  analysis_id: string
  device_id: string
  status: AnalysisStatus
  captured_at: string
  weight_g: number | null
  health_score: number | null
  has_blood: boolean | null
  has_mucus: boolean | null
  color: string | null
  shape: string | null
  frequency: number | null
  advice: string | null
  raw_features: Record<string, unknown> | null
  foreign_objects: ForeignObjects | null
  error_message: string | null
  created_at: string
}

// ---------- 3. GET /api/records ----------
export interface RecordItem {
  analysis_id: string
  device_id: string
  captured_at: string
  status: AnalysisStatus
  health_score: number | null
  has_blood: boolean | null
  has_mucus: boolean | null
  color: string | null
  shape: string | null
  foreign_objects: ForeignObjects | null
}

export interface RecordsResponse {
  items: RecordItem[]
  total: number
  page: number
  page_size: number
}

export interface RecordsQuery {
  device_id?: string
  status?: string
  has_blood?: boolean
  start_time?: string
  end_time?: string
  page?: number
  page_size?: number
}

// ---------- 4. GET /api/trend ----------
export interface TrendPoint {
  date: string
  count: number
  avg_score: number | null
  has_blood_count: number
  has_mucus_count: number
  frequency: number | null
}

export interface TrendSummary {
  avg_score: number | null
  abnormal_count: number
  min_score: number | null
  trend_direction: TrendDirection
}

export interface TrendResponse {
  device_id: string
  days: number
  points: TrendPoint[]
  summary: TrendSummary
}

// ---------- 5. POST /api/alert ----------
export interface AlertItem {
  alert_id: string
  analysis_id: string | null
  device_id: string
  type: string
  level: AlertLevel
  message: string
  is_confirmed: boolean
  confirmed_at: string | null
  created_at: string
}

export interface AlertListResponse {
  items: AlertItem[]
  total: number
  page: number
  page_size: number
}

export interface AlertListQuery {
  device_id?: string
  level?: string
  is_confirmed?: boolean
  page?: number
  page_size?: number
}

export interface AlertConfirmResult {
  alert_id: string
  is_confirmed: boolean
  confirmed_at: string
}

// ---------- 6. POST /api/chat —— AI 健康助手对话 ----------
export type ChatRole = 'user' | 'assistant'

/** 多轮历史元素 */
export interface ChatHistoryItem {
  role: ChatRole
  content: string
}

/** 知识库引用来源 */
export interface ChatSource {
  id: string
  title: string
  score: number
}

/** 回答模式：llm=走大模型；degraded=降级为规则回答（不是错误） */
export type ChatMode = 'llm' | 'degraded'

/** 非流式响应 data */
export interface ChatReplyData {
  reply: string
  sources: ChatSource[]
  mode: ChatMode
  reason: string | null
  latency_ms: number
}

/** 流式 SSE 事件（data: <json> 帧的 type 分支） */
export type ChatStreamEvent =
  | { type: 'start'; sources: ChatSource[]; mode: ChatMode; reason: string | null }
  | { type: 'delta'; text: string }
  | { type: 'done'; reply: string; mode: ChatMode; reason: string | null; latency_ms?: number }
  | { type: 'error'; reason: string }

/** chat 请求体（stream 由调用方决定） */
export interface ChatRequest {
  question: string
  device_id?: string
  history?: ChatHistoryItem[]
}

// ---------- 7. /api/diary —— 养猫日记 ----------
export interface DiaryItem {
  id: number
  device_id: string | null
  diary_date: string // YYYY-MM-DD
  mood: string | null
  content: string
  health_score: number | null
  note: string | null
  image_url: string | null // 如 /uploads/diary/xxx.png
  created_at: string
  updated_at: string
}

export interface DiaryListResponse {
  items: DiaryItem[]
  total: number
  page: number
  page_size: number
}

export interface DiaryCreate {
  content: string
  diary_date?: string
  device_id?: string
  mood?: string
  health_score?: number
  note?: string
  image_url?: string
}

export type DiaryUpdate = Partial<DiaryCreate>

export interface DiaryListQuery {
  device_id?: string
  start_date?: string
  end_date?: string
  page?: number
  page_size?: number
}

// ---------- 8. /api/cats —— 猫咪档案 ----------
export interface CatOut {
  cat_id: string
  cat_name: string
  device_id: string | null
  age_months: number | null
  gender: string | null // male / female / unknown
  breed: string | null
  baseline_color: string | null
  baseline_shape: string | null
  baseline_weight_g: number | null
  notes: string | null
  avatar_url: string | null // 如 /uploads/cats/xxx.png；空则前端用默认头像
  created_at: string
  updated_at: string
}

export interface CatCreate {
  cat_name: string
  device_id?: string
  age_months?: number
  gender?: string
  breed?: string
  baseline_color?: string
  baseline_shape?: string
  baseline_weight_g?: number
  notes?: string
  avatar_url?: string
}

export type CatUpdate = Partial<CatCreate>

// ---------- 10. /api/settings/vlm —— VLM 运行时配置（字段严格对齐 API.md 第 10 节） ----------
export interface VlmSettings {
  configured: boolean
  source: 'runtime' | 'env' | 'none'
  api_base: string
  model: string
  /** 脱敏串，如 sk-***abcd；未配置为 null。前端绝不要尝试还原明文 */
  api_key_masked: string | null
}

export interface VlmTestResult {
  ok: boolean
  model: string
  latency_ms: number
  error: string | null
}

/** 保存 / 测试入参：只传需要更新的字段；api_key 留空表示不改动（清除语义由后端另行处理） */
export interface VlmSettingsUpdate {
  api_base?: string
  api_key?: string
  model?: string
}

// ---------- 11. /api/settings/wifi —— 设备 WiFi 配置（字段对齐 API.md 第 11 节） ----------
export interface DeviceWifiStatus {
  /** 后端是否在局域网中找到了设备并能访问其配置服务 */
  online: boolean
  device_id?: string | null
  mode?: 'sta' | 'ap' | string | null
  connected?: boolean
  ssid?: string | null
  rssi?: number | null
  ip?: string | null
  /** 设备 NVS 中是否已有网页/监测页保存的 WiFi 配置 */
  saved?: boolean
}

export interface WifiNetwork {
  ssid: string
  rssi: number
  secure: boolean
}

export interface DeviceWifiScanResult {
  networks: WifiNetwork[]
}

export interface DeviceWifiSaveBody {
  ssid: string
  password: string
  device_id?: string
}

export interface DeviceWifiSaveResult {
  message: string
}
