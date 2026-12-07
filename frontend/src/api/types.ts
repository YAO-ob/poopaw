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
