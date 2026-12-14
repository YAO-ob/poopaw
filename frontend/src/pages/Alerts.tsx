import { useCallback, useEffect, useState } from 'react'
import { Search, Check, ChevronLeft, ChevronRight } from 'lucide-react'
import { listAlerts, confirmAlert } from '../api/endpoints'
import type { AlertItem, AlertListQuery } from '../api/types'
import { ApiError } from '../api/client'
import { toast } from '../components/Toast'
import { Loading, Empty, ErrorBox } from '../components/State'
import { LevelBadge } from '../components/Badges'
import { formatDateTime } from '../utils/format'
import { useCatDeviceId } from '../store/CatContext'

const PAGE_SIZE = 10

// 已知告警类型的中文标签（未知值回退展示原始 type，不自创字段）
const TYPE_LABEL: Record<string, string> = {
  blood: '带血',
  mucus: '带粘液',
  abnormal_color: '颜色异常',
  low_score: '健康分偏低',
  high_frequency: '排便频繁',
}

function typeLabel(t: string): string {
  return TYPE_LABEL[t] || t
}

export default function Alerts() {
  const [deviceId, setDeviceId] = useCatDeviceId()
  const [level, setLevel] = useState('')
  const [confirmed, setConfirmed] = useState('') // '' | 'true' | 'false'
  const [page, setPage] = useState(1)

  const [items, setItems] = useState<AlertItem[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [confirmingId, setConfirmingId] = useState<string | null>(null)

  const buildQuery = useCallback((): AlertListQuery => {
    const q: AlertListQuery = { page, page_size: PAGE_SIZE }
    if (deviceId.trim()) q.device_id = deviceId.trim()
    if (level) q.level = level
    if (confirmed === 'true') q.is_confirmed = true
    else if (confirmed === 'false') q.is_confirmed = false
    return q
  }, [deviceId, level, confirmed, page])

  const fetchList = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await listAlerts(buildQuery())
      setItems(res.items)
      setTotal(res.total)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '加载告警失败')
      setItems([])
      setTotal(0)
    } finally {
      setLoading(false)
    }
  }, [buildQuery])

  useEffect(() => {
    fetchList()
  }, [fetchList])

  const applyFilters = () => setPage(1)

  const resetFilters = () => {
    setDeviceId('')
    setLevel('')
    setConfirmed('')
    setPage(1)
  }

  const handleConfirm = async (alertId: string) => {
    setConfirmingId(alertId)
    try {
      await confirmAlert(alertId)
      toast.success('告警已确认')
      fetchList()
    } catch (e) {
      if (e instanceof ApiError && e.code === 40900) {
        // 重复确认：后端返回 40900，友好提示“已确认”并刷新列表同步状态
        toast.info('该告警已确认，无需重复确认')
        fetchList()
      } else {
        toast.error(e instanceof ApiError ? e.message : '确认失败')
      }
    } finally {
      setConfirmingId(null)
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-800">告警中心</h1>
        <p className="mt-1 text-sm text-slate-500">
          异常告警查询与确认（POST /api/alert，action=list / confirm）。
        </p>
      </div>

      {/* 筛选 */}
      <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-5">
          <div>
            <label className="mb-1 block text-xs text-slate-500">设备编号</label>
            <input
              value={deviceId}
              onChange={(e) => setDeviceId(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && applyFilters()}
              className="w-full rounded-xl border border-orange-200 px-2 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
              placeholder="device_id"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-500">级别</label>
            <select
              value={level}
              onChange={(e) => setLevel(e.target.value)}
              className="w-full rounded-xl border border-orange-200 px-2 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
            >
              <option value="">全部</option>
              <option value="info">提示</option>
              <option value="warning">警告</option>
              <option value="critical">严重</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-500">确认状态</label>
            <select
              value={confirmed}
              onChange={(e) => setConfirmed(e.target.value)}
              className="w-full rounded-xl border border-orange-200 px-2 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
            >
              <option value="">全部</option>
              <option value="false">未确认</option>
              <option value="true">已确认</option>
            </select>
          </div>
          <div className="col-span-2 flex items-end gap-2 lg:col-span-2">
            <button
              onClick={applyFilters}
              className="inline-flex items-center gap-1 rounded-xl bg-brand-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-brand-700"
            >
              <Search className="h-3.5 w-3.5" /> 查询
            </button>
            <button
              onClick={resetFilters}
              className="rounded-xl border border-orange-200 px-3 py-1.5 text-sm text-slate-600 hover:bg-orange-50/50"
            >
              重置
            </button>
          </div>
        </div>
      </div>

      {/* 列表 */}
      <div className="overflow-hidden rounded-2xl border border-orange-100 bg-white shadow-sm shadow-orange-100/40">
        {loading ? (
          <Loading />
        ) : error ? (
          <ErrorBox message={error} onRetry={fetchList} />
        ) : items.length === 0 ? (
          <Empty message="暂无告警" />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-orange-50/40 text-xs text-slate-500">
                <tr>
                  <th className="px-4 py-3 text-left font-medium">创建时间</th>
                  <th className="px-4 py-3 text-left font-medium">设备</th>
                  <th className="px-4 py-3 text-left font-medium">级别</th>
                  <th className="px-4 py-3 text-left font-medium">类型</th>
                  <th className="px-4 py-3 text-left font-medium">告警内容</th>
                  <th className="px-4 py-3 text-left font-medium">关联分析</th>
                  <th className="px-4 py-3 text-left font-medium">状态</th>
                  <th className="px-4 py-3 text-left font-medium">确认时间</th>
                  <th className="px-4 py-3 text-left font-medium">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-orange-100/60">
                {items.map((a) => (
                  <tr key={a.alert_id} className="hover:bg-orange-50/50">
                    <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                      {formatDateTime(a.created_at)}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{a.device_id}</td>
                    <td className="px-4 py-3">
                      <LevelBadge level={a.level} />
                    </td>
                    <td className="px-4 py-3 text-slate-600">{typeLabel(a.type)}</td>
                    <td className="max-w-xs px-4 py-3 text-slate-700">{a.message}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-400">
                      {a.analysis_id ? a.analysis_id.slice(0, 8) + '…' : '-'}
                    </td>
                    <td className="px-4 py-3">
                      {a.is_confirmed ? (
                        <span className="inline-flex rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-700">
                          已确认
                        </span>
                      ) : (
                        <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500">
                          未确认
                        </span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">
                      {a.confirmed_at ? formatDateTime(a.confirmed_at) : '-'}
                    </td>
                    <td className="px-4 py-3">
                      <button
                        onClick={() => handleConfirm(a.alert_id)}
                        disabled={a.is_confirmed || confirmingId === a.alert_id}
                        className="inline-flex items-center gap-1 rounded-xl border border-brand-200 bg-brand-50 px-2.5 py-1 text-xs font-medium text-brand-700 hover:bg-brand-100 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        <Check className="h-3 w-3" />
                        {confirmingId === a.alert_id ? '确认中…' : '确认'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!loading && !error && items.length > 0 && (
          <div className="flex items-center justify-between border-t border-orange-100/70 px-4 py-3 text-sm text-slate-600">
            <span>
              共 {total} 条 · 第 {page} / {totalPages} 页
            </span>
            <div className="flex items-center gap-1">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center rounded-xl border border-orange-200 px-2.5 py-1 text-xs disabled:opacity-40 hover:bg-orange-50/50"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <button
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="inline-flex items-center rounded-xl border border-orange-200 px-2.5 py-1 text-xs disabled:opacity-40 hover:bg-orange-50/50"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
