/**
 * 接口封装层 —— 5 个接口，路径与字段严格对齐 backend/API.md。
 * baseURL 已含 /api 前缀（见 client.ts），这里只写相对路径。
 */
import { get, post } from './client'
import type {
  AlertConfirmResult,
  AlertListQuery,
  AlertListResponse,
  AnalysisDetail,
  RecordsQuery,
  RecordsResponse,
  TrendResponse,
  UploadParams,
  UploadResult,
} from './types'

/** 1. POST /api/upload —— 上传图片创建分析记录（multipart/form-data） */
export function uploadAnalysis(params: UploadParams): Promise<UploadResult> {
  const fd = new FormData()
  fd.append('file', params.file)
  fd.append('device_id', params.device_id)
  fd.append('timestamp', String(params.timestamp))
  if (params.weight_g !== undefined && params.weight_g !== null) {
    fd.append('weight_g', String(params.weight_g))
  }
  return post<UploadResult>('/upload', fd)
}

/** 2. GET /api/analysis/{id} —— 查询单次分析结果（轮询用） */
export function getAnalysis(id: string): Promise<AnalysisDetail> {
  return get<AnalysisDetail>(`/analysis/${encodeURIComponent(id)}`)
}

/** 3. GET /api/records —— 分页查询历史记录 */
export function getRecords(query: RecordsQuery): Promise<RecordsResponse> {
  const params: Record<string, unknown> = {}
  if (query.device_id) params.device_id = query.device_id
  if (query.status) params.status = query.status
  if (query.has_blood !== undefined && query.has_blood !== null) {
    params.has_blood = query.has_blood
  }
  if (query.start_time) params.start_time = query.start_time
  if (query.end_time) params.end_time = query.end_time
  params.page = query.page ?? 1
  params.page_size = query.page_size ?? 20
  return get<RecordsResponse>('/records', params)
}

/** 4. GET /api/trend —— 健康趋势数据 */
export function getTrend(device_id: string, days = 7): Promise<TrendResponse> {
  return get<TrendResponse>('/trend', { device_id, days })
}

/** 5a. POST /api/alert {action:"list"} —— 告警列表分页 */
export function listAlerts(query: AlertListQuery): Promise<AlertListResponse> {
  return post<AlertListResponse>('/alert', { action: 'list', ...query })
}

/** 5b. POST /api/alert {action:"confirm", alert_id} —— 确认告警 */
export function confirmAlert(alert_id: string): Promise<AlertConfirmResult> {
  return post<AlertConfirmResult>('/alert', { action: 'confirm', alert_id })
}
