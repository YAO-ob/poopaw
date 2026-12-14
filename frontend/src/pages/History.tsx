import { useCallback, useEffect, useState } from 'react'
import { Search, ChevronLeft, ChevronRight, X } from 'lucide-react'
import { getRecords, getAnalysis } from '../api/endpoints'
import type { AnalysisDetail, RecordItem, RecordsQuery } from '../api/types'
import { ApiError } from '../api/client'
import { toast } from '../components/Toast'
import { Loading, Empty, ErrorBox } from '../components/State'
import { BoolBadge, ScoreBadge, StatusBadge } from '../components/Badges'
import AnalysisDetailView from '../components/AnalysisDetailView'
import { formatDateTime } from '../utils/format'
import { useCatDeviceId } from '../store/CatContext'

const PAGE_SIZE = 10

function toIso(value: string): string | undefined {
  if (!value) return undefined
  const d = new Date(value)
  return isNaN(d.getTime()) ? undefined : d.toISOString()
}

export default function History() {
  const [deviceId, setDeviceId] = useCatDeviceId()
  const [status, setStatus] = useState('')
  const [hasBlood, setHasBlood] = useState('') // '' | 'true' | 'false'
  const [startStr, setStartStr] = useState('')
  const [endStr, setEndStr] = useState('')
  const [page, setPage] = useState(1)

  const [items, setItems] = useState<RecordItem[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // 详情抽屉
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detail, setDetail] = useState<AnalysisDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)

  const buildQuery = useCallback((): RecordsQuery => {
    const q: RecordsQuery = { page, page_size: PAGE_SIZE }
    if (deviceId.trim()) q.device_id = deviceId.trim()
    if (status) q.status = status
    if (hasBlood === 'true') q.has_blood = true
    else if (hasBlood === 'false') q.has_blood = false
    q.start_time = toIso(startStr)
    q.end_time = toIso(endStr)
    return q
  }, [deviceId, status, hasBlood, startStr, endStr, page])

  const fetchList = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await getRecords(buildQuery())
      setItems(res.items)
      setTotal(res.total)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '加载记录失败')
      setItems([])
      setTotal(0)
    } finally {
      setLoading(false)
    }
  }, [buildQuery])

  useEffect(() => {
    fetchList()
  }, [fetchList])

  // 切换筛选条件时回到第一页
  const applyFilters = () => setPage(1)

  const resetFilters = () => {
    setDeviceId('')
    setStatus('')
    setHasBlood('')
    setStartStr('')
    setEndStr('')
    setPage(1)
  }

  const openDetail = async (id: string) => {
    setSelectedId(id)
    setDetail(null)
    setDetailError(null)
    setDetailLoading(true)
    try {
      setDetail(await getAnalysis(id))
    } catch (e) {
      setDetailError(e instanceof ApiError ? e.message : '加载详情失败')
    } finally {
      setDetailLoading(false)
    }
  }

  const closeDetail = () => {
    setSelectedId(null)
    setDetail(null)
    setDetailError(null)
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-800">历史记录</h1>
        <p className="mt-1 text-sm text-slate-500">
          分页查询分析记录（GET /api/records），点击行可查看完整分析详情。
        </p>
      </div>

      {/* 筛选 */}
      <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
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
            <label className="mb-1 block text-xs text-slate-500">状态</label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="w-full rounded-xl border border-orange-200 px-2 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
            >
              <option value="">全部</option>
              <option value="pending">排队中</option>
              <option value="processing">分析中</option>
              <option value="completed">已完成</option>
              <option value="failed">失败</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-500">带血</label>
            <select
              value={hasBlood}
              onChange={(e) => setHasBlood(e.target.value)}
              className="w-full rounded-xl border border-orange-200 px-2 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
            >
              <option value="">全部</option>
              <option value="true">带血</option>
              <option value="false">不带血</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-500">起始时间</label>
            <input
              type="datetime-local"
              value={startStr}
              onChange={(e) => setStartStr(e.target.value)}
              className="w-full rounded-xl border border-orange-200 px-2 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-500">结束时间</label>
            <input
              type="datetime-local"
              value={endStr}
              onChange={(e) => setEndStr(e.target.value)}
              className="w-full rounded-xl border border-orange-200 px-2 py-1.5 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
          <div className="flex items-end gap-2">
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

      {/* 表格 */}
      <div className="overflow-hidden rounded-2xl border border-orange-100 bg-white shadow-sm shadow-orange-100/40">
        {loading ? (
          <Loading />
        ) : error ? (
          <ErrorBox message={error} onRetry={fetchList} />
        ) : items.length === 0 ? (
          <Empty message="暂无记录" hint="调整筛选条件或上传新图片后再试" />
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-orange-50/40 text-xs text-slate-500">
                <tr>
                  <th className="px-4 py-3 text-left font-medium">采集时间</th>
                  <th className="px-4 py-3 text-left font-medium">设备</th>
                  <th className="px-4 py-3 text-left font-medium">状态</th>
                  <th className="px-4 py-3 text-left font-medium">健康分</th>
                  <th className="px-4 py-3 text-left font-medium">带血</th>
                  <th className="px-4 py-3 text-left font-medium">带粘液</th>
                  <th className="px-4 py-3 text-left font-medium">颜色</th>
                  <th className="px-4 py-3 text-left font-medium">性状</th>
                  <th className="px-4 py-3 text-left font-medium">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-orange-100/60">
                {items.map((r) => (
                  <tr
                    key={r.analysis_id}
                    className="cursor-pointer hover:bg-orange-50/50"
                    onClick={() => openDetail(r.analysis_id)}
                  >
                    <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                      {formatDateTime(r.captured_at)}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">{r.device_id}</td>
                    <td className="px-4 py-3">
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1.5">
                        <ScoreBadge score={r.health_score} />
                        {r.foreign_objects?.detected && (
                          <span className="inline-flex items-center rounded-lg bg-red-100 px-1.5 py-0.5 text-xs font-medium text-red-700">
                            异物
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <BoolBadge value={r.has_blood} danger />
                    </td>
                    <td className="px-4 py-3">
                      <BoolBadge value={r.has_mucus} danger />
                    </td>
                    <td className="px-4 py-3 text-slate-600">{r.color ?? '-'}</td>
                    <td className="px-4 py-3 text-slate-600">{r.shape ?? '-'}</td>
                    <td className="px-4 py-3">
                      <button
                        onClick={(e) => {
                          e.stopPropagation()
                          openDetail(r.analysis_id)
                        }}
                        className="text-brand-600 hover:underline"
                      >
                        详情
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* 分页 */}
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

      {/* 详情抽屉 */}
      {selectedId && (
        <div className="fixed inset-0 z-40 flex justify-end">
          <div
            className="absolute inset-0 bg-black/30"
            onClick={closeDetail}
          />
          <div className="relative h-full w-full max-w-xl overflow-y-auto rounded-l-2xl bg-white p-5 shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-800">分析详情</h2>
              <button
                onClick={closeDetail}
                className="rounded p-1 text-slate-400 hover:bg-orange-50 hover:text-slate-600"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {detailLoading ? (
              <Loading label="加载详情…" />
            ) : detailError ? (
              <ErrorBox message={detailError} onRetry={() => selectedId && openDetail(selectedId)} />
            ) : detail ? (
              <AnalysisDetailView detail={detail} />
            ) : null}
          </div>
        </div>
      )}
    </div>
  )
}
