/**
 * 接口封装层 —— 5 个接口，路径与字段严格对齐 backend/API.md。
 * baseURL 已含 /api 前缀（见 client.ts），这里只写相对路径。
 */
import { get, post, put, del } from './client'
import { API_BASE_URL } from '../config'
import type {
  AlertConfirmResult,
  AlertListQuery,
  AlertListResponse,
  AnalysisDetail,
  ChatMode,
  ChatReplyData,
  ChatRequest,
  ChatSource,
  ChatStreamEvent,
  CatCreate,
  CatOut,
  CatUpdate,
  DeviceWifiSaveBody,
  DeviceWifiSaveResult,
  DeviceWifiScanResult,
  DeviceWifiStatus,
  VlmSettings,
  VlmSettingsUpdate,
  VlmTestResult,
  DiaryCreate,
  DiaryItem,
  DiaryListQuery,
  DiaryListResponse,
  DiaryUpdate,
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

/** 6a. POST /api/chat {stream:false} —— 一次性返回完整回答 */
export function chatReply(req: ChatRequest): Promise<ChatReplyData> {
  return post<ChatReplyData>('/chat', { ...req, stream: false })
}

/** 流式回调集合（按 SSE 事件 type 分支） */
export interface ChatStreamHandlers {
  onStart?: (sources: ChatSource[], mode: ChatMode, reason: string | null) => void
  onDelta?: (text: string) => void
  onDone?: (reply: string, mode: ChatMode, reason: string | null) => void
  /** 流内 error 事件：随后仍会跟 done，无需据此中断 */
  onError?: (reason: string) => void
  /** 网络层错误（连不上 / HTTP 非 2xx / 读取中断） */
  onNetworkError?: (message: string) => void
}

/**
 * 6b. POST /api/chat {stream:true} —— 流式 SSE 逐字回调。
 * 用原生 fetch 读取 response.body，维护 buffer 按 \n\n 切事件、
 * 对事件内多行 data: 拼接后 JSON.parse，确保跨 chunk 的帧稳定解析。
 */
export async function streamChat(
  req: ChatRequest,
  handlers: ChatStreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let resp: Response
  try {
    resp = await fetch(`${API_BASE_URL}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...req, stream: true }),
      signal,
    })
  } catch (e) {
    handlers.onNetworkError?.(e instanceof Error ? e.message : '网络请求失败')
    return
  }

  if (!resp.ok || !resp.body) {
    let msg = `请求失败（HTTP ${resp.status}）`
    try {
      const env = (await resp.json()) as { message?: string }
      if (env?.message) msg = env.message
    } catch {
      /* 非 JSON 错误体忽略 */
    }
    handlers.onNetworkError?.(msg)
    return
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let sep: number
      while ((sep = buffer.indexOf('\n\n')) !== -1) {
        const rawEvent = buffer.slice(0, sep)
        buffer = buffer.slice(sep + 2)
        const dataStr = rawEvent
          .split('\n')
          .filter((l) => l.startsWith('data:'))
          .map((l) => l.slice(5).trimStart())
          .join('')
        if (!dataStr) continue
        let evt: ChatStreamEvent
        try {
          evt = JSON.parse(dataStr)
        } catch {
          // 跨 chunk 未拼完的帧，跳过等后续 buffer 补齐
          continue
        }
        switch (evt.type) {
          case 'start':
            handlers.onStart?.(evt.sources, evt.mode, evt.reason)
            break
          case 'delta':
            handlers.onDelta?.(evt.text)
            break
          case 'done':
            handlers.onDone?.(evt.reply, evt.mode, evt.reason)
            break
          case 'error':
            handlers.onError?.(evt.reason)
            break
        }
      }
    }
  } catch (e) {
    if ((e as Error).name === 'AbortError') return
    handlers.onNetworkError?.(e instanceof Error ? e.message : '流式读取中断')
  } finally {
    reader.releaseLock()
  }
}

/** 7. 养猫日记 /api/diary —— 字段严格对齐 API.md 第 7 节 */

/** 7.3 GET /api/diary —— 列表（分页 + 筛选），按日期倒序 */
export function listDiaries(query: DiaryListQuery): Promise<DiaryListResponse> {
  // 转成 Record 以匹配 get 的 params 签名；axios 会自动忽略值为 undefined 的字段
  return get<DiaryListResponse>('/diary', query as Record<string, unknown>)
}

/** 7.4 GET /api/diary/{id} —— 单条详情 */
export function getDiary(id: number): Promise<DiaryItem> {
  return get<DiaryItem>(`/diary/${id}`)
}

/** 7.2 POST /api/diary —— 新建日记 */
export function createDiary(body: DiaryCreate): Promise<DiaryItem> {
  return post<DiaryItem>('/diary', body)
}

/** 7.5 PUT /api/diary/{id} —— 更新日记（只传要改的字段） */
export function updateDiary(id: number, body: DiaryUpdate): Promise<DiaryItem> {
  return put<DiaryItem>(`/diary/${id}`, body)
}

/** 7.6 DELETE /api/diary/{id} —— 删除日记 */
export function deleteDiary(id: number): Promise<{ id: number; deleted: boolean }> {
  return del<{ id: number; deleted: boolean }>(`/diary/${id}`)
}

/** 7.7 POST /api/diary/upload —— 上传日记照片（multipart/form-data，字段名必须是 file） */
export async function uploadDiaryImage(file: File): Promise<{ image_url: string }> {
  const fd = new FormData()
  fd.append('file', file)
  return post<{ image_url: string }>('/diary/upload', fd)
}

/** 8. 猫咪档案 /api/cats —— 字段严格对齐 API.md 第 8 节 */

/** 8.3 GET /api/cats —— 档案列表（可按 device_id 过滤），按创建时间倒序 */
export function listCats(device_id?: string): Promise<CatOut[]> {
  const params: Record<string, unknown> = {}
  if (device_id) params.device_id = device_id
  return get<CatOut[]>('/cats', params)
}

/** 8.4 GET /api/cats/{cat_id} —— 单条详情 */
export function getCat(cat_id: string): Promise<CatOut> {
  return get<CatOut>(`/cats/${encodeURIComponent(cat_id)}`)
}

/** 8.2 POST /api/cats —— 新建档案 */
export function createCat(body: CatCreate): Promise<CatOut> {
  return post<CatOut>('/cats', body)
}

/** 8.5 PUT /api/cats/{cat_id} —— 更新档案（只传要改的字段） */
export function updateCat(cat_id: string, body: CatUpdate): Promise<CatOut> {
  return put<CatOut>(`/cats/${encodeURIComponent(cat_id)}`, body)
}

/** 8.6 DELETE /api/cats/{cat_id} —— 删除档案 */
export function deleteCat(cat_id: string): Promise<{ cat_id: string; deleted: boolean }> {
  return del<{ cat_id: string; deleted: boolean }>(`/cats/${encodeURIComponent(cat_id)}`)
}

/** 8.7 POST /api/cats/avatar —— 上传猫咪头像（multipart/form-data，字段名必须是 file） */
export async function uploadCatAvatar(file: File): Promise<{ avatar_url: string }> {
  const fd = new FormData()
  fd.append('file', file)
  return post<{ avatar_url: string }>('/cats/avatar', fd)
}

/** 8.8 GET /api/cats/by-device/{device_id} —— 按设备查档案（无档案返回 null，HTTP 仍 200，非错误） */
export function getCatByDevice(device_id: string): Promise<CatOut | null> {
  return get<CatOut | null>(`/cats/by-device/${encodeURIComponent(device_id)}`)
}

/** 10. VLM 运行时配置 /api/settings/vlm —— 字段严格对齐 API.md 第 10 节 */

/** 10.2 GET /api/settings/vlm —— 查询当前配置（api_key 仅返回脱敏串，无明文） */
export function getVlmSettings(): Promise<VlmSettings> {
  return get<VlmSettings>('/settings/vlm')
}

/** 10.3 POST /api/settings/vlm —— 保存运行时配置，保存后立即生效 */
export function saveVlmSettings(body: VlmSettingsUpdate): Promise<VlmSettings> {
  return post<VlmSettings>('/settings/vlm', body)
}

/** 10.4 POST /api/settings/vlm/test —— 测试连通性（不保存），body 可传当前表单值 */
export function testVlmSettings(body?: VlmSettingsUpdate): Promise<VlmTestResult> {
  return post<VlmTestResult>('/settings/vlm/test', body ?? {})
}

/** 11. 设备 WiFi 配置 /api/settings/wifi —— 字段严格对齐 API.md 第 11 节 */

/** 11.1 GET /api/settings/wifi —— 查询设备当前 WiFi 状态（设备离线时 online=false，HTTP 仍 200） */
export function getDeviceWifiStatus(): Promise<DeviceWifiStatus> {
  return get<DeviceWifiStatus>('/settings/wifi')
}

/** 11.2 POST /api/settings/wifi/scan —— 让设备扫描周围 WiFi（约 10 秒，设备会短暂重连） */
export function scanDeviceWifi(): Promise<DeviceWifiScanResult> {
  return post<DeviceWifiScanResult>('/settings/wifi/scan')
}

/** 11.3 POST /api/settings/wifi —— 保存 WiFi 到设备 NVS（设备随后重启重连） */
export function saveDeviceWifi(body: DeviceWifiSaveBody): Promise<DeviceWifiSaveResult> {
  return post<DeviceWifiSaveResult>('/settings/wifi', body)
}
