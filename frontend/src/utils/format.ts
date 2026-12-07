/** 格式化工具：后端时间已是东八区 ISO8601，直接展示。 */

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

/** "2026-12-08T10:00:00+08:00" → "2026-12-08 10:00" */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '-'
  const d = new Date(iso)
  if (isNaN(d.getTime())) return iso
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}`
}

/** "2026-12-08" */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '-'
  const d = new Date(iso)
  if (isNaN(d.getTime())) return iso
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** 健康分颜色（越高越健康） */
export function scoreColorClass(score: number | null): string {
  if (score === null || score === undefined) return 'text-slate-400'
  if (score >= 80) return 'text-emerald-600'
  if (score >= 60) return 'text-amber-600'
  return 'text-red-600'
}

/** 健康分背景徽章颜色 */
export function scoreBadgeClass(score: number | null): string {
  if (score === null || score === undefined) return 'bg-slate-100 text-slate-500'
  if (score >= 80) return 'bg-emerald-100 text-emerald-700'
  if (score >= 60) return 'bg-amber-100 text-amber-700'
  return 'bg-red-100 text-red-700'
}

export function formatScore(score: number | null): string {
  return score === null || score === undefined ? '-' : String(score)
}

export function formatWeight(g: number | null): string {
  return g === null || g === undefined ? '-' : `${g} g`
}
