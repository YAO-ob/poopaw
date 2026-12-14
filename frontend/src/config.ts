// 后端 API 基地址：优先读 .env 中的 VITE_API_BASE_URL，缺省回退到本地开发地址。
// 注意：baseURL 已包含 /api 前缀，各接口路径直接写 /upload、/analysis/{id} 等。
export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ||
  'http://127.0.0.1:8000/api'

/** 后端根地址（不含 /api），用于拼接 /uploads/... 等静态资源。 */
export const API_ROOT: string = API_BASE_URL.replace(/\/api$/, '')
