import { AlertTriangle } from 'lucide-react'
import type { ForeignObjects } from '../api/types'

/**
 * 异物识别警示卡片。
 * - fo 为 null / undefined / detected===false 时不渲染（老记录 / 未见异物均静默）。
 * - detected===true 时醒目展示：items 列表 + 置信度（百分比）。
 * 实时分析页与历史详情共用 AnalysisDetailView，故在此一处渲染即可覆盖两端。
 */
export default function ForeignObjectCard({
  fo,
}: {
  fo: ForeignObjects | null | undefined
}) {
  if (!fo?.detected) return null

  const items = Array.isArray(fo.items) ? fo.items : []
  const conf = typeof fo.confidence === 'number' ? fo.confidence : null
  const pct = conf !== null ? Math.round(conf * 100) : null

  return (
    <div className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800 shadow-sm shadow-red-100/50">
      <div className="flex flex-wrap items-center gap-2">
        <AlertTriangle className="h-5 w-5 shrink-0 text-red-600" />
        <span className="font-semibold">误食异物</span>
        {pct !== null && (
          <span className="ml-auto rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-700">
            置信度 {pct}%
          </span>
        )}
      </div>

      {items.length > 0 ? (
        <ul className="mt-2 space-y-1">
          {items.map((it, i) => (
            <li key={i} className="flex items-start gap-1.5">
              <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-red-500" />
              <span className="text-red-900">{it}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1 text-xs text-red-600">检测到异物，但未识别出具体类别</p>
      )}

      <p className="mt-2 text-[11px] text-red-600/80">
        建议尽快排查猫咪是否误食异物，持续观察，必要时就医。
      </p>
    </div>
  )
}
