/**
 * 统一 HTTP 客户端：axios 实例 + 响应信封解包 + 友好错误文案。
 *
 * 后端约定：所有接口返回 { code, message, data }。
 *  - 成功：HTTP 200，code = 0，data 为业务数据 → 解包后直接返回 data。
 *  - 业务失败：HTTP 4xx/5xx，body 仍为信封 { code, message, data:null } → 抛 ApiError。
 *  - 422 校验失败同样走信封（FastAPI RequestValidationError 已被转成信封）。
 *
 * 调用方捕获 ApiError 后，可读取 .code / .httpStatus / .message 决定是
 * 弹 toast 还是展示内联错误态。
 */
import axios, { AxiosError } from 'axios'
import { API_BASE_URL } from '../config'
import type { ApiEnvelope } from './types'

export class ApiError extends Error {
  code: number
  httpStatus?: number
  constructor(code: number, message: string, httpStatus?: number) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.httpStatus = httpStatus
  }
}

/** 错误码 → 友好文案（对齐 API.md 0.5 错误码表） */
export function friendlyErrorMessage(
  httpStatus: number | undefined,
  code: number,
  serverMessage: string,
): string {
  // 无响应：网络不可达 / 后端未启动 / CORS 拦截
  if (httpStatus === undefined || httpStatus === 0) {
    return '无法连接到服务器，请确认后端已启动（默认 http://127.0.0.1:8000）'
  }
  switch (code) {
    case 40000:
      return serverMessage || '请求参数错误，请检查输入'
    case 40400:
      return serverMessage || '资源不存在，记录可能已被删除'
    case 40900:
      // 告警已确认 / 记录已终态等冲突；具体文案由调用方按场景覆盖
      return serverMessage || '状态冲突，操作未能执行'
    case 42200:
      return '请求参数校验失败，请检查输入内容'
    case 50000:
      return '服务器内部错误，请稍后重试'
    case 50300:
      return serverMessage || '分析服务暂不可用，请稍后重试'
    default:
      if (httpStatus >= 500) return '服务器内部错误，请稍后重试'
      if (httpStatus === 404) return '资源不存在'
      if (httpStatus === 422) return '请求参数校验失败，请检查输入内容'
      if (httpStatus === 409) return '状态冲突，操作未能执行'
      return serverMessage || `请求失败（HTTP ${httpStatus}）`
  }
}

export const http = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
})

// 响应拦截：解包统一信封
http.interceptors.response.use(
  (resp) => {
    const env = resp.data as ApiEnvelope<unknown> | undefined
    if (env && typeof env.code === 'number') {
      if (env.code !== 0) {
        throw new ApiError(env.code, env.message || '请求失败', resp.status)
      }
      return env.data
    }
    // 非信封响应（理论不会出现）原样返回
    return resp.data
  },
  (error: AxiosError) => {
    let code = 0
    let message = ''
    const data = error.response?.data as ApiEnvelope<unknown> | undefined
    if (data && typeof data.code === 'number') {
      code = data.code
      message = data.message || ''
    }
    const httpStatus = error.response?.status
    throw new ApiError(code, friendlyErrorMessage(httpStatus, code, message), httpStatus)
  },
)

/** 类型安全的 GET：直接返回解包后的 data */
export async function get<T>(url: string, params?: Record<string, unknown>): Promise<T> {
  return (await http.get(url, { params })) as unknown as T
}

/** 类型安全的 POST：直接返回解包后的 data。body 可为对象或 FormData */
export async function post<T>(url: string, body?: unknown): Promise<T> {
  return (await http.post(url, body)) as unknown as T
}

/** 类型安全的 PUT：直接返回解包后的 data */
export async function put<T>(url: string, body?: unknown): Promise<T> {
  return (await http.put(url, body)) as unknown as T
}

/** 类型安全的 DELETE：直接返回解包后的 data */
export async function del<T>(url: string): Promise<T> {
  return (await http.delete(url)) as unknown as T
}
