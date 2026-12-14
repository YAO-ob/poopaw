import type { AlertLevel, AnalysisStatus } from '../api/types'
import { scoreBadgeClass, formatScore } from '../utils/format'

const STATUS_MAP: Record<AnalysisStatus, { label: string; cls: string }> = {
  pending: { label: '排队中', cls: 'bg-slate-100 text-slate-600' },
  processing: { label: '分析中', cls: 'bg-orange-100 text-orange-700' },
  completed: { label: '已完成', cls: 'bg-emerald-100 text-emerald-700' },
  failed: { label: '失败', cls: 'bg-red-100 text-red-700' },
}

export function StatusBadge({ status }: { status: AnalysisStatus }) {
  const m = STATUS_MAP[status] || {
    label: status,
    cls: 'bg-slate-100 text-slate-600',
  }
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${m.cls}`}
    >
      {m.label}
    </span>
  )
}

const LEVEL_MAP: Record<AlertLevel, { label: string; cls: string }> = {
  info: { label: '提示', cls: 'bg-orange-100/70 text-orange-700' },
  warning: { label: '警告', cls: 'bg-amber-100 text-amber-700' },
  critical: { label: '严重', cls: 'bg-red-100 text-red-700' },
}

export function LevelBadge({ level }: { level: AlertLevel }) {
  const m = LEVEL_MAP[level] || {
    label: level,
    cls: 'bg-slate-100 text-slate-600',
  }
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${m.cls}`}
    >
      {m.label}
    </span>
  )
}

/** 布尔可空字段：带血 / 带粘液等，true 红色高亮 */
export function BoolBadge({
  value,
  trueLabel = '是',
  falseLabel = '否',
  danger = false,
}: {
  value: boolean | null
  trueLabel?: string
  falseLabel?: string
  danger?: boolean
}) {
  if (value === null || value === undefined) {
    return <span className="text-slate-400">-</span>
  }
  if (value) {
    return (
      <span
        className={`inline-flex rounded-lg px-1.5 py-0.5 text-xs font-medium ${
          danger ? 'bg-red-100 text-red-700' : 'bg-emerald-100 text-emerald-700'
        }`}
      >
        {trueLabel}
      </span>
    )
  }
  return <span className="text-slate-500">{falseLabel}</span>
}

export function ScoreBadge({ score }: { score: number | null }) {
  return (
    <span
      className={`inline-flex min-w-[2.5rem] justify-center rounded-xl px-2 py-0.5 text-sm font-semibold ${scoreBadgeClass(
        score,
      )}`}
    >
      {formatScore(score)}
    </span>
  )
}
