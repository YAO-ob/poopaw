// 后端 API 基地址：开发模式走 Vite 代理（/api -> http://127.0.0.1:8000），
// 这样手机/电脑访问前端都能连到后端，无需关心电脑 IP。生产部署时再用 VITE_API_BASE_URL 覆盖。
// 注意：baseURL 已包含 /api 前缀，各接口路径直接写 /upload、/analysis/{id} 等。
export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ||
  '/api'

/** 后端根地址（不含 /api），用于拼接 /uploads/... 等静态资源。 */
export const API_ROOT: string = API_BASE_URL.replace(/\/api$/, '')
