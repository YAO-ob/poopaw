import { useCallback, useEffect, useMemo, useState } from 'react'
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
  ReferenceLine,
} from 'recharts'
import { TrendingUp, TrendingDown, Minus, Activity, AlertTriangle, Target } from 'lucide-react'
import { getTrend, getRecords, getAnalysis } from '../api/endpoints'
import type { AnalysisDetail, RecordItem, TrendResponse } from '../api/types'
import { ApiError } from '../api/client'
import { toast } from '../components/Toast'
import { Loading, Empty, ErrorBox } from '../components/State'
import { useCat, useCatDeviceId } from '../store/CatContext'

const DIRECTION_META = {
  up: { label: '上升', icon: TrendingUp, cls: 'text-emerald-600' },
  down: { label: '下降', icon: TrendingDown, cls: 'text-red-600' },
  flat: { label: '平稳', icon: Minus, cls: 'text-slate-500' },
} as const

/** 单次拉取详情用于体重趋势的最大记录数（避免 N+1 过大） */
const MAX_DETAIL_FOR_WEIGHT = 50

function pad(n: number) {
  return String(n).padStart(2, '0')
}
/** 浏览器本地时区的日期部分 YYYY-MM-DD，与 trend.points.date 对齐 */
function datePart(iso: string): string {
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export default function Trend() {
  const { currentCat } = useCat()
  const [deviceId, setDeviceId] = useCatDeviceId()
  const [days, setDays] = useState(7)
  const [data, setData] = useState<TrendResponse | null>(null)
  // 列表记录（含 color/shape，用于颜色/性状基线偏离）
  const [records, setRecords] = useState<RecordItem[]>([])
  // 详情记录（含 weight_g，列表 RecordOut 不含体重，故按需拉详情画体重趋势）
  const [details, setDetails] = useState<AnalysisDetail[]>([])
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

  // 列表（便宜）：拿 color/shape + analysis_id
  const fetchRecords = useCallback(async (dev: string) => {
    if (!dev.trim()) {
      setRecords([])
      return
    }
    try {
      const res = await getRecords({ device_id: dev.trim(), page: 1, page_size: 100 })
      setRecords(res.items)
    } catch {
      setRecords([])
    }
  }, [])

  // 详情（N+1，限流）：拿 weight_g 画体重趋势 + 最新体重偏离
  const fetchDetails = useCallback(async (dev: string) => {
    if (!dev.trim()) {
      setDetails([])
      return
    }
    try {
      const res = await getRecords({ device_id: dev.trim(), page: 1, page_size: 100 })
      const ids = [...res.items]
        .sort((a, b) => (a.captured_at < b.captured_at ? 1 : -1))
        .slice(0, MAX_DETAIL_FOR_WEIGHT)
        .map((r) => r.analysis_id)
      const dets = await Promise.all(ids.map((id) => getAnalysis(id).catch(() => null)))
      setDetails(dets.filter((d): d is AnalysisDetail => d !== null))
    } catch {
      setDetails([])
    }
  }, [])

  // 切换猫（deviceId 变化）时自动刷新；days 仍由「查询」按钮手动触发
  useEffect(() => {
    if (deviceId.trim()) {
      fetchTrend(deviceId, days)
      fetchRecords(deviceId)
      fetchDetails(deviceId)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deviceId])

  const summary = data?.summary
  const points = data?.points ?? []
  const hasScoreData = points.some((p) => p.avg_score !== null)
  const dirMeta = summary ? DIRECTION_META[summary.trend_direction] : DIRECTION_META.flat
  const DirIcon = dirMeta.icon

  // 当前猫基线（来自档案，供参考线 + 偏离提示）
  const baseline = {
    color: currentCat?.baseline_color ?? null,
    shape: currentCat?.baseline_shape ?? null,
    weight: currentCat?.baseline_weight_g ?? null,
  }
  const hasBaseline = !!(baseline.color || baseline.shape || baseline.weight !== null)

  // 列表里最新一条（颜色/性状）
  const latestRecord = useMemo<RecordItem | null>(
    () => [...records].sort((a, b) => (a.captured_at < b.captured_at ? 1 : -1))[0] ?? null,
    [records],
  )
  // 详情里最新一条（体重）
  const latestDetail = useMemo<AnalysisDetail | null>(
    () => [...details].sort((a, b) => (a.captured_at < b.captured_at ? 1 : -1))[0] ?? null,
    [details],
  )

  // 体重按天聚合（取当天最后一条非空 weight_g），与 trend 日期对齐
  const weightData = useMemo(() => {
    const map = new Map<string, number>()
    const sorted = [...details].sort((a, b) => (a.captured_at < b.captured_at ? -1 : 1))
    for (const d of sorted) {
      if (d.weight_g !== null) map.set(datePart(d.captured_at), d.weight_g)
    }
    return points.map((p) => ({ date: p.date, weight: map.get(p.date) ?? null }))
  }, [details, points])
  const hasWeightData = weightData.some((d) => d.weight !== null)

  // 偏离判断：体重偏差 >15% 视为偏离；颜色/性状与最新记录不同视为偏离
  const weightDeviation = (() => {
    const lw = latestDetail?.weight_g
    const bw = baseline.weight
    if (bw === null || lw == null) return null
    const diff = lw - bw
    const pct = Math.abs(diff) / bw
    return { diff, pct, deviating: pct > 0.15 }
  })()
  const colorDeviating = !!(
    baseline.color && latestRecord?.color && latestRecord.color !== baseline.color
  )
  const shapeDeviating = !!(
    baseline.shape && latestRecord?.shape && latestRecord.shape !== baseline.shape
  )
  const anyDeviation = !!(weightDeviation?.deviating || colorDeviating || shapeDeviating)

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
          onClick={() => {
            fetchTrend(deviceId, days)
            fetchRecords(deviceId)
            fetchDetails(deviceId)
          }}
          disabled={loading}
          className="rounded-xl bg-brand-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-brand-700 disabled:opacity-60"
        >
          查询
        </button>
      </div>

      {/* 基线对比提示（当前猫有档案基线时展示） */}
      {hasBaseline && (
        <div
          className={`rounded-2xl border p-4 shadow-sm ${
            anyDeviation ? 'border-amber-200 bg-amber-50/60' : 'border-orange-100 bg-white'
          }`}
        >
          <div className="flex items-center gap-2">
            <Target
              className={`h-4 w-4 ${anyDeviation ? 'text-amber-600' : 'text-brand-500'}`}
            />
            <span className="text-sm font-semibold text-slate-700">健康基线（来自猫咪档案）</span>
            {anyDeviation && (
              <span className="ml-auto rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-700">
                检测到偏离
              </span>
            )}
          </div>
          <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs">
            {baseline.color && (
              <span className="text-slate-500">
                基线颜色：<span className="font-medium text-slate-700">{baseline.color}</span>
                {colorDeviating && latestRecord && (
                  <span className="ml-1 text-red-600">· 最新 {latestRecord.color} 偏离</span>
                )}
              </span>
            )}
            {baseline.shape && (
              <span className="text-slate-500">
                基线性状：<span className="font-medium text-slate-700">{baseline.shape}</span>
                {shapeDeviating && latestRecord && (
                  <span className="ml-1 text-red-600">· 最新 {latestRecord.shape} 偏离</span>
                )}
              </span>
            )}
            {baseline.weight !== null && (
              <span className="text-slate-500">
                基线体重：<span className="font-medium text-slate-700">{baseline.weight} g</span>
                {weightDeviation && latestDetail && (
                  <span
                    className={`ml-1 ${
                      weightDeviation.deviating ? 'text-red-600' : 'text-emerald-600'
                    }`}
                  >
                    · 最新 {latestDetail.weight_g} g（{weightDeviation.diff > 0 ? '+' : ''}
                    {weightDeviation.diff} g）
                  </span>
                )}
              </span>
            )}
          </div>
        </div>
      )}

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

          {/* 体重趋势 + 基线参考线（体重详情来自 GET /api/analysis/{id}，列表不含体重） */}
          {(hasWeightData || baseline.weight !== null) && (
            <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
              <div className="mb-3 flex items-center gap-2">
                <Activity className="h-4 w-4 text-sky-600" />
                <h2 className="text-sm font-semibold text-slate-700">体重趋势</h2>
                {baseline.weight !== null && (
                  <span className="text-[11px] text-slate-400">
                    虚线为基线 {baseline.weight} g，偏离超 15% 的点标红
                  </span>
                )}
              </div>
              {hasWeightData ? (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={weightData} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#fbe3cd" />
                      <XAxis dataKey="date" tick={{ fontSize: 12, fill: '#a89584' }} />
                      <YAxis
                        tick={{ fontSize: 12, fill: '#a89584' }}
                        label={{ value: '体重(g)', angle: -90, position: 'insideLeft', fontSize: 12, fill: '#a89584' }}
                      />
                      <Tooltip content={<WeightTooltip baseline={baseline.weight} />} />
                      {baseline.weight !== null && (
                        <ReferenceLine
                          y={baseline.weight}
                          stroke="#94a3b8"
                          strokeDasharray="5 5"
                          label={{ value: `基线 ${baseline.weight}g`, position: 'right', fill: '#64748b', fontSize: 11 }}
                        />
                      )}
                      <Line
                        type="monotone"
                        dataKey="weight"
                        name="体重"
                        stroke="#0ea5e9"
                        strokeWidth={2}
                        connectNulls
                        dot={<WeightDot baseline={baseline.weight} />}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <Empty message="该时段暂无体重数据" hint="检测记录包含体重后将生成趋势" />
              )}
            </div>
          )}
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

/** 体重散点：偏离基线 >15% 标红 */
function WeightDot({ baseline, cx, cy, payload }: any) {
  const w: number | null = payload?.weight
  let fill = '#0ea5e9'
  if (baseline !== null && baseline !== undefined && w !== null && w !== undefined) {
    if (Math.abs(w - baseline) / baseline > 0.15) fill = '#ef4444'
  }
  return <circle cx={cx} cy={cy} r={3} fill={fill} stroke="#fff" strokeWidth={1} />
}

function WeightTooltip({ active, payload, label, baseline }: any) {
  if (!active || !payload?.length) return null
  const w = payload[0].payload?.weight
  return (
    <div className="rounded-xl border border-orange-100 bg-white px-3 py-2 text-xs shadow">
      <p className="font-medium text-slate-700">{label}</p>
      <p className="text-slate-600">
        体重：<span className="font-semibold text-sky-600">{w ?? '-'} g</span>
      </p>
      {baseline !== null && baseline !== undefined && (
        <p className="text-slate-400">基线：{baseline} g</p>
      )}
    </div>
  )
}
