import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  Heart,
  TrendingUp,
  Plus,
  ArrowRight,
  Cat as CatIcon,
} from 'lucide-react'
import { ResponsiveContainer, AreaChart, Area, Tooltip, YAxis } from 'recharts'
import { getRecords, listAlerts, getTrend } from '../api/endpoints'
import type { RecordItem, TrendResponse } from '../api/types'
import { ApiError } from '../api/client'
import { useCat } from '../store/CatContext'
import CatAvatar from '../components/CatAvatar'
import { ScoreBadge } from '../components/Badges'
import { Loading, ErrorBox } from '../components/State'

function pad(n: number) {
  return String(n).padStart(2, '0')
}
/** 浏览器本地时区的今天 YYYY-MM-DD，与后端 +08:00 出参做日期对齐 */
function todayStrLocal(): string {
  const d = new Date()
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
function datePart(iso: string): string {
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export default function Dashboard() {
  const { currentCat, loadingCats } = useCat()
  const navigate = useNavigate()
  const deviceId = currentCat?.device_id ?? ''

  const [records, setRecords] = useState<RecordItem[]>([])
  const [trend, setTrend] = useState<TrendResponse | null>(null)
  const [activeAlerts, setActiveAlerts] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (dev: string) => {
    if (!dev.trim()) {
      setRecords([])
      setTrend(null)
      setActiveAlerts(0)
      setError(null)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const [rec, al, tr] = await Promise.all([
        getRecords({ device_id: dev.trim(), page: 1, page_size: 100 }),
        listAlerts({ device_id: dev.trim(), is_confirmed: false, page: 1, page_size: 1 }),
        getTrend(dev.trim(), 7),
      ])
      setRecords(rec.items)
      setActiveAlerts(al.total)
      setTrend(tr)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '加载总览失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(deviceId)
  }, [load, deviceId])

  const today = todayStrLocal()
  const todayCount = records.filter((r) => datePart(r.captured_at) === today).length
  const latestScore =
    records
      .filter((r) => r.status === 'completed' && r.health_score !== null)
      .sort((a, b) => (a.captured_at < b.captured_at ? 1 : -1))[0]?.health_score ?? null
  const spark = (trend?.points ?? []).map((p) => ({ date: p.date, score: p.avg_score }))
  const hasSpark = spark.some((p) => p.score !== null)
  const weekAvg = trend?.summary.avg_score

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-800">总览</h1>
        <p className="mt-1 text-sm text-slate-500">当前猫咪的健康概览，切换右上角猫咪即可联动全部数据。</p>
      </div>

      {!currentCat ? (
        <div className="rounded-2xl border border-dashed border-orange-200 bg-white/60 p-12 text-center">
          <CatIcon className="mx-auto h-12 w-12 text-brand-300" />
          <p className="mt-3 text-base font-medium text-slate-600">还没有选择猫咪</p>
          <p className="mt-1 text-sm text-slate-400">先添加猫咪档案并关联设备，即可看到健康总览</p>
          <button
            onClick={() => navigate('/cats')}
            className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600"
          >
            <Plus className="h-4 w-4" /> 去添加猫咪
          </button>
        </div>
      ) : !deviceId ? (
        <div className="rounded-2xl border border-orange-100 bg-white p-8 text-center shadow-sm">
          <p className="text-base font-medium text-slate-600">
            「{currentCat.cat_name}」还没有关联设备
          </p>
          <p className="mt-1 text-sm text-slate-400">去档案页关联设备编号后，即可查看检测与趋势</p>
          <button
            onClick={() => navigate('/cats')}
            className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600"
          >
            管理档案 <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      ) : loading ? (
        <Loading label="加载总览…" />
      ) : error ? (
        <ErrorBox message={error} onRetry={() => load(deviceId)} />
      ) : (
        <>
          {/* 当前猫咪 */}
          <div className="flex items-center gap-4 rounded-2xl border border-orange-100 bg-white p-5 shadow-sm shadow-orange-100/40">
            <CatAvatar cat={currentCat} size={64} />
            <div className="min-w-0 flex-1">
              <p className="text-lg font-semibold text-slate-800">{currentCat.cat_name}</p>
              <p className="mt-0.5 font-mono text-xs text-slate-400">
                设备：{deviceId}
              </p>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => navigate('/realtime')}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-3 py-2 text-xs font-medium text-white hover:bg-brand-600"
              >
                <Activity className="h-3.5 w-3.5" /> 去检测
              </button>
              <button
                onClick={() => navigate('/cats')}
                className="rounded-xl border border-orange-200 px-3 py-2 text-xs font-medium text-slate-600 hover:bg-orange-50"
              >
                管理档案
              </button>
            </div>
          </div>

          {/* 指标卡片 */}
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatCard
              label="今日检测次数"
              value={String(todayCount)}
              icon={<Activity className="h-4 w-4 text-brand-500" />}
            />
            <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
              <div className="flex items-center justify-between">
                <p className="text-xs text-slate-500">最新健康分</p>
                <Heart className="h-4 w-4 text-red-400" />
              </div>
              <div className="mt-2">
                <ScoreBadge score={latestScore} />
              </div>
            </div>
            <StatCard
              label="活跃告警"
              value={String(activeAlerts)}
              accent={activeAlerts > 0 ? 'text-red-600' : 'text-slate-700'}
              icon={<AlertTriangle className={`h-4 w-4 ${activeAlerts > 0 ? 'text-red-500' : 'text-slate-300'}`} />}
            />
            <StatCard
              label="近 7 天平均分"
              value={weekAvg !== null && weekAvg !== undefined ? String(weekAvg) : '-'}
              accent="text-emerald-600"
              icon={<TrendingUp className="h-4 w-4 text-emerald-500" />}
            />
          </div>

          {/* 近 7 天健康分 sparkline */}
          <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
            <div className="mb-2 flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-semibold text-slate-700">近 7 天平均健康分趋势</h2>
            </div>
            {hasSpark ? (
              <div className="h-32">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={spark} margin={{ top: 5, right: 10, left: -10, bottom: 0 }}>
                    <defs>
                      <linearGradient id="scoreGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#f97316" stopOpacity={0.35} />
                        <stop offset="100%" stopColor="#f97316" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <YAxis hide domain={[0, 100]} />
                    <Tooltip
                      content={({ active, payload, label }) =>
                        active && payload?.length ? (
                          <div className="rounded-lg border border-orange-100 bg-white px-2 py-1 text-xs shadow">
                            <span className="text-slate-500">{label}：</span>
                            <span className="font-semibold text-brand-600">
                              {payload[0].value ?? '-'}
                            </span>
                          </div>
                        ) : null
                      }
                    />
                    <Area
                      type="monotone"
                      dataKey="score"
                      stroke="#f97316"
                      strokeWidth={2}
                      fill="url(#scoreGrad)"
                      connectNulls
                      dot={{ r: 2 }}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="py-8 text-center text-sm text-slate-400">
                暂无趋势数据，上传图片完成分析后将生成
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}

function StatCard({
  label,
  value,
  accent = 'text-slate-700',
  icon,
}: {
  label: string
  value: string
  accent?: string
  icon?: React.ReactNode
}) {
  return (
    <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
      <div className="flex items-center justify-between">
        <p className="text-xs text-slate-500">{label}</p>
        {icon}
      </div>
      <p className={`mt-2 text-2xl font-bold ${accent}`}>{value}</p>
    </div>
  )
}
