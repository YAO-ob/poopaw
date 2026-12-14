import type { AnalysisDetail } from '../api/types'
import { formatDateTime, formatScore, formatWeight, scoreColorClass } from '../utils/format'
import { BoolBadge, StatusBadge } from './Badges'
import ForeignObjectCard from './ForeignObjectCard'

/** 分析结果详情展示：覆盖 API.md 中 GET /api/analysis/{id} 的全部字段。 */
export default function AnalysisDetailView({ detail }: { detail: AnalysisDetail }) {
  const isTerminal = detail.status === 'completed' || detail.status === 'failed'
  const rawJson =
    detail.raw_features !== null && detail.raw_features !== undefined
      ? JSON.stringify(detail.raw_features, null, 2)
      : null

  return (
    <div className="space-y-4">
      {/* 顶部：状态 + 健康分 + 建议 */}
      <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
        <div className="flex items-center gap-3">
          <span className="text-xs text-slate-400">状态</span>
          <StatusBadge status={detail.status} />
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-slate-400">健康分</span>
          <span className={`text-3xl font-bold ${scoreColorClass(detail.health_score)}`}>
            {formatScore(detail.health_score)}
          </span>
          <span className="text-xs text-slate-400">/ 100</span>
        </div>
        {detail.frequency !== null && (
          <div className="text-xs text-slate-500">
            近 24h 排便频次：<span className="font-medium text-slate-700">{detail.frequency} 次</span>
          </div>
        )}
      </div>

      {/* 失败原因 */}
      {detail.status === 'failed' && detail.error_message && (
        <div className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <p className="font-semibold">分析失败原因</p>
          <p className="mt-1 break-all">{detail.error_message}</p>
        </div>
      )}

      {/* 建议 */}
      {detail.status === 'completed' && detail.advice && (
        <div className="rounded-2xl border border-orange-100 bg-orange-50 p-4 text-sm text-orange-900">
          <p className="font-semibold">健康建议</p>
          <p className="mt-1 whitespace-pre-wrap">{detail.advice}</p>
        </div>
      )}

      {/* 异物识别警示（detected===true 才展示，null / false 静默） */}
      {detail.status === 'completed' && <ForeignObjectCard fo={detail.foreign_objects} />}

      {/* 指标网格 */}
      <div className="grid grid-cols-2 gap-3 rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40 text-sm md:grid-cols-3">
        <Field label="分析 ID" value={detail.analysis_id} mono />
        <Field label="设备编号" value={detail.device_id} mono />
        <Field label="采集时间" value={formatDateTime(detail.captured_at)} />
        <Field label="入库时间" value={formatDateTime(detail.created_at)} />
        <Field label="称重" value={formatWeight(detail.weight_g)} />
        <Field
          label="颜色"
          value={detail.color ?? '-'}
        />
        <Field label="性状" value={detail.shape ?? '-'} />
        <Field label="带血" valueNode={<BoolBadge value={detail.has_blood} danger />} />
        <Field label="带粘液" valueNode={<BoolBadge value={detail.has_mucus} danger />} />
      </div>

      {/* 原始特征（追溯用） */}
      {isTerminal && (
        <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
          <p className="mb-2 text-xs font-medium text-slate-500">
            raw_features（AI 原始特征，供追溯 / 二次分析）
          </p>
          {rawJson ? (
            <pre className="max-h-72 overflow-auto rounded bg-slate-900 p-3 text-xs leading-relaxed text-slate-100">
              {rawJson}
            </pre>
          ) : (
            <p className="text-xs text-slate-400">无</p>
          )}
        </div>
      )}
    </div>
  )
}

function Field({
  label,
  value,
  valueNode,
  mono,
}: {
  label: string
  value?: string
  valueNode?: React.ReactNode
  mono?: boolean
}) {
  return (
    <div>
      <p className="text-[11px] uppercase tracking-wide text-slate-400">{label}</p>
      {valueNode ?? (
        <p className={`mt-0.5 text-slate-800 ${mono ? 'break-all font-mono text-xs' : ''}`}>
          {value ?? '-'}
        </p>
      )}
    </div>
  )
}
