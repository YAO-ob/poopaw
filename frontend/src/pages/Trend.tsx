import { useCallback, useEffect, useState } from 'react'
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts'
import { TrendingUp, TrendingDown, Minus, Activity, AlertTriangle } from 'lucide-react'
import { getTrend } from '../api/endpoints'
import type { TrendResponse } from '../api/types'
import { ApiError } from '../api/client'
import { toast } from '../components/Toast'
import { Loading, Empty, ErrorBox } from '../components/State'

const DIRECTION_META = {
  up: { label: '上升', icon: TrendingUp, cls: 'text-emerald-600' },
  down: { label: '下降', icon: TrendingDown, cls: 'text-red-600' },
  flat: { label: '平稳', icon: Minus, cls: 'text-slate-500' },
} as const

export default function Trend() {
  const [deviceId, setDeviceId] = useState('LITTER-001')
  const [days, setDays] = useState(7)
  const [data, setData] = useState<TrendResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fetchTrend = useCallback(async (dev: string, d: number) => {
    if (!dev.trim()) {
      toast.warning('请填写设备编号')
      return
    }
    setLoading(true)
    setError(null)
    try {
      setData(await getTrend(dev.trim(), d))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '加载趋势数据失败')
      setData(null)
    } finally {
      setLoading(false)
    }
  }, [])

  // 首次加载默认设备
  useEffect(() => {
    fetchTrend('LITTER-001', 7)
  }, [fetchTrend])

  const summary = data?.summary
  const points = data?.points ?? []
  const hasScoreData = points.some((p) => p.avg_score !== null)
  const dirMeta = summary ? DIRECTION_META[summary.trend_direction] : DIRECTION_META.flat
  const DirIcon = dirMeta.icon

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-800">健康趋势</h1>
        <p className="mt-1 text-sm text-slate-500">
          按天聚合的健康趋势（GET /api/trend），展示平均健康分与排便 / 带血次数。
        </p>
      </div>

      {/* 查询条件 */}
      <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
        <div>
          <label className="mb-1 block text-xs text-slate-500">设备编号</label>
          <input
            value={deviceId}
            onChange={(e) => setDeviceId(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && fetchTrend(deviceId, days)}
            className="w-48 rounded-xl border border-orange-200 px-3 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
            placeholder="device_id"
          />
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-500">统计天数</label>
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="rounded-xl border border-orange-200 px-3 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
          >
            <option value={7}>近 7 天</option>
            <option value={14}>近 14 天</option>
            <option value={30}>近 30 天</option>
          </select>
        </div>
        <button
          onClick={() => fetchTrend(deviceId, days)}
          disabled={loading}
          className="rounded-xl bg-brand-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-60"
        >
          查询
        </button>
      </div>

      {loading ? (
        <Loading label="加载趋势数据…" />
      ) : error ? (
        <ErrorBox message={error} onRetry={() => fetchTrend(deviceId, days)} />
      ) : !data ? (
        <Empty message="暂无趋势数据" />
      ) : (
        <>
          {/* 汇总卡片 */}
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <SummaryCard
              label="窗口平均健康分"
              value={summary?.avg_score !== null ? String(summary?.avg_score) : '-'}
              sub={`${data.days} 天窗口`}
              accent="text-brand-600"
            />
            <SummaryCard
              label="异常次数"
              value={String(summary?.abnormal_count ?? 0)}
              sub="带血或带粘液"
              accent="text-red-600"
              icon={<AlertTriangle className="h-4 w-4 text-red-500" />}
            />
            <SummaryCard
              label="最低健康分"
              value={summary?.min_score !== null ? String(summary?.min_score) : '-'}
              sub="窗口内最低"
              accent="text-amber-600"
            />
            <SummaryCard
              label="趋势方向"
              value={dirMeta.label}
              sub="前后半段均分对比"
              accent={dirMeta.cls}
              icon={<DirIcon className={`h-4 w-4 ${dirMeta.cls}`} />}
            />
          </div>

          {/* 折线图：平均健康分 */}
          <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
            <div className="mb-3 flex items-center gap-2">
              <Activity className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-slate-700">平均健康分趋势</h2>
            </div>
            {hasScoreData ? (
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={points} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#fbe3cd" />
                    <XAxis dataKey="date" tick={{ fontSize: 12, fill: '#a89584' }} />
                    <YAxis
                      domain={[0, 100]}
                      tick={{ fontSize: 12, fill: '#a89584' }}
                      label={{ value: '健康分', angle: -90, position: 'insideLeft', fontSize: 12, fill: '#a89584' }}
                    />
                    <Tooltip content={<ScoreTooltip />} />
                    <Line
                      type="monotone"
                      dataKey="avg_score"
                      name="平均健康分"
                      stroke="#f97316"
                      strokeWidth={2}
                      dot={{ r: 3 }}
                      connectNulls
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <Empty message="该时段暂无健康分数据" hint="上传图片完成分析后将生成趋势" />
            )}
          </div>

          {/* 柱状图：排便次数 + 带血次数 */}
          <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
            <h2 className="mb-3 text-sm font-semibold text-slate-700">
              每日排便次数 / 带血次数
            </h2>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={points} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#fbe3cd" />
                  <XAxis dataKey="date" tick={{ fontSize: 12, fill: '#a89584' }} />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fontSize: 12, fill: '#a89584' }}
                    label={{ value: '次数', angle: -90, position: 'insideLeft', fontSize: 12, fill: '#a89584' }}
                  />
                  <Tooltip content={<CountTooltip />} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="count" name="排便次数" fill="#fb923c" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="has_blood_count" name="带血次数" fill="#ef4444" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function SummaryCard({
  label,
  value,
  sub,
  accent,
  icon,
}: {
  label: string
  value: string
  sub?: string
  accent: string
  icon?: React.ReactNode
}) {
  return (
    <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-500">{label}</p>
        {icon}
      </div>
      <p className={`mt-2 text-2xl font-bold ${accent}`}>{value}</p>
      {sub && <p className="mt-1 text-[11px] text-slate-400">{sub}</p>}
    </div>
  )
}

function ScoreTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="rounded-xl border border-orange-100 bg-white px-3 py-2 text-xs shadow">
      <p className="font-medium text-slate-700">{label}</p>
      <p className="text-slate-600">
        平均健康分：<span className="font-semibold text-brand-600">{p.avg_score ?? '-'}</span>
      </p>
      <p className="text-slate-500">排便次数：{p.count}</p>
    </div>
  )
}

function CountTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="rounded-xl border border-orange-100 bg-white px-3 py-2 text-xs shadow">
      <p className="font-medium text-slate-700">{label}</p>
      <p className="text-slate-600">排便次数：{p.count}</p>
      <p className="text-red-600">带血次数：{p.has_blood_count}</p>
      <p className="text-amber-600">带粘液次数：{p.has_mucus_count}</p>
    </div>
  )
}
