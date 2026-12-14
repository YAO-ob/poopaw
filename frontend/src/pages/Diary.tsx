import { useCallback, useEffect, useState } from 'react'
import type { ChangeEvent } from 'react'
import { Plus, Pencil, Trash2, X, Loader2, Image as ImageIcon } from 'lucide-react'
import {
  listDiaries,
  createDiary,
  updateDiary,
  deleteDiary,
  uploadDiaryImage,
} from '../api/endpoints'
import type { DiaryCreate, DiaryItem, DiaryUpdate } from '../api/types'
import { ApiError } from '../api/client'
import { API_ROOT } from '../config'
import { toast } from '../components/Toast'
import { Loading, Empty, ErrorBox } from '../components/State'
import { ScoreBadge } from '../components/Badges'
import { formatDate } from '../utils/format'
import { useCatDeviceId } from '../store/CatContext'

/** 本地日期 YYYY-MM-DD（避免 toISOString 的时区偏移） */
function todayStr(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** 心情标签颜色：预设 good/normal/bad，自由文本走中性橙 */
function moodClass(mood: string): string {
  switch (mood) {
    case 'good':
      return 'bg-emerald-100 text-emerald-700'
    case 'normal':
      return 'bg-slate-100 text-slate-600'
    case 'bad':
      return 'bg-red-100 text-red-700'
    default:
      return 'bg-orange-100 text-orange-700'
  }
}

function moodLabel(mood: string): string {
  if (mood === 'good') return '心情好'
  if (mood === 'normal') return '一般'
  if (mood === 'bad') return '心情差'
  return mood
}

/** 健康评分进度条颜色（与 scoreBadgeClass 阈值一致：≥80 绿 / 60-79 橙 / <60 红） */
function scoreBarClass(score: number): string {
  if (score >= 80) return 'bg-emerald-400'
  if (score >= 60) return 'bg-amber-400'
  return 'bg-red-400'
}

const MOOD_PRESETS = ['good', 'normal', 'bad'] as const

interface DiaryForm {
  content: string
  diary_date: string
  device_id: string
  mood: string
  /** 用字符串承载输入框，空串表示不提交该字段 */
  health_score: string
  note: string
  image_url: string
}

const emptyForm = (): DiaryForm => ({
  content: '',
  diary_date: todayStr(),
  device_id: '',
  mood: '',
  health_score: '',
  note: '',
  image_url: '',
})

export default function Diary() {
  const [deviceId, setDeviceId] = useCatDeviceId()
  const [items, setItems] = useState<DiaryItem[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<DiaryItem | null>(null)
  const [form, setForm] = useState<DiaryForm>(emptyForm())
  const [uploading, setUploading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)

  const fetchList = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await listDiaries({
        device_id: deviceId.trim() || undefined,
        page: 1,
        page_size: 100,
      })
      // 后端已按日期倒序，这里再兜底排一次，保证展示顺序稳定
      setItems([...res.items].sort((a, b) => (a.diary_date < b.diary_date ? 1 : -1)))
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '加载日记失败')
      setItems([])
    } finally {
      setLoading(false)
    }
  }, [deviceId])

  // 设备筛选输入做 400ms 防抖，避免每个字符都打一次后端
  useEffect(() => {
    const t = window.setTimeout(() => {
      fetchList()
    }, 400)
    return () => window.clearTimeout(t)
  }, [fetchList])

  const openCreate = () => {
    setEditing(null)
    setForm(emptyForm())
    setModalOpen(true)
  }

  const openEdit = (item: DiaryItem) => {
    setEditing(item)
    setForm({
      content: item.content,
      diary_date: item.diary_date,
      device_id: item.device_id ?? '',
      mood: item.mood ?? '',
      health_score: item.health_score === null ? '' : String(item.health_score),
      note: item.note ?? '',
      image_url: item.image_url ?? '',
    })
    setModalOpen(true)
  }

  const closeModal = () => {
    if (submitting || uploading) return
    setModalOpen(false)
  }

  const onPickImage = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const res = await uploadDiaryImage(file)
      setForm((f) => ({ ...f, image_url: res.image_url }))
      toast.success('图片上传成功')
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : '图片上传失败')
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const buildBody = (): DiaryCreate | DiaryUpdate => {
    const body: DiaryCreate = {
      content: form.content.trim(),
    }
    if (form.diary_date) body.diary_date = form.diary_date
    if (form.device_id.trim()) body.device_id = form.device_id.trim()
    if (form.mood.trim()) body.mood = form.mood.trim()
    if (form.health_score !== '') {
      const n = Number(form.health_score)
      if (!Number.isNaN(n)) body.health_score = Math.min(100, Math.max(0, Math.round(n)))
    }
    if (form.note.trim()) body.note = form.note.trim()
    if (form.image_url) body.image_url = form.image_url
    return body
  }

  const onSubmit = async () => {
    if (!form.content.trim()) {
      toast.error('请填写日记正文')
      return
    }
    setSubmitting(true)
    try {
      if (editing) {
        await updateDiary(editing.id, buildBody())
        toast.success('日记已更新')
      } else {
        await createDiary(buildBody() as DiaryCreate)
        toast.success('日记已创建')
      }
      setModalOpen(false)
      fetchList()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : '保存失败')
    } finally {
      setSubmitting(false)
    }
  }

  const onDelete = async (item: DiaryItem) => {
    if (!window.confirm(`确定删除 ${formatDate(item.diary_date)} 的日记吗？此操作不可恢复。`)) {
      return
    }
    setDeletingId(item.id)
    try {
      await deleteDiary(item.id)
      toast.success('日记已删除')
      fetchList()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : '删除失败')
    } finally {
      setDeletingId(null)
    }
  }

  const inputCls =
    'w-full rounded-xl border border-orange-200 bg-white px-3 py-2 text-sm text-slate-700 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100'

  return (
    <div className="space-y-6">
      {/* 顶部：标题 + 设备筛选 + 写日记 */}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-800">养猫日记</h1>
          <p className="mt-1 text-sm text-slate-500">
            记录每日猫咪状态（/api/diary，字段严格对齐 API.md 第 7 节）。
          </p>
        </div>
        <div className="flex items-end gap-2">
          <div>
            <label className="mb-1 block text-xs text-slate-500">设备编号（可选筛选）</label>
            <input
              value={deviceId}
              onChange={(e) => setDeviceId(e.target.value)}
              placeholder="device_id"
              className="w-52 rounded-xl border border-orange-200 bg-white px-3 py-2 text-sm placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
            />
          </div>
          <button
            onClick={openCreate}
            className="inline-flex h-[38px] items-center gap-1.5 rounded-xl bg-brand-500 px-4 text-sm font-medium text-white shadow-sm shadow-orange-200 transition hover:bg-brand-600"
          >
            <Plus className="h-4 w-4" /> 写日记
          </button>
        </div>
      </div>

      {/* 时间线列表 */}
      <div className="rounded-2xl border border-orange-100 bg-white p-5 shadow-sm shadow-orange-100/40">
        {loading ? (
          <Loading label="加载日记中…" />
        ) : error ? (
          <ErrorBox message={error} onRetry={fetchList} />
        ) : items.length === 0 ? (
          <Empty
            message="还没有日记"
            hint={deviceId.trim() ? '该设备暂无日记，换个编号或点击右上角写日记' : '点击右上角「写日记」开始记录'}
          />
        ) : (
          <div className="relative space-y-5 border-l-2 border-orange-100 pl-6">
            {items.map((item) => (
              <div key={item.id} className="relative">
                <span className="absolute -left-[29px] top-5 h-3 w-3 rounded-full bg-brand-400 ring-4 ring-orange-50" />
                <div className="rounded-2xl border border-orange-100 bg-white p-4 shadow-sm shadow-orange-100/40 transition hover:shadow-md hover:shadow-orange-100/60">
                  {/* 卡片头：日期 + 心情 + 设备 + 操作 */}
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-base font-semibold text-slate-800">
                        {formatDate(item.diary_date)}
                      </span>
                      {item.mood && (
                        <span
                          className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${moodClass(
                            item.mood,
                          )}`}
                        >
                          {moodLabel(item.mood)}
                        </span>
                      )}
                      {item.device_id && (
                        <span className="font-mono text-xs text-slate-400">{item.device_id}</span>
                      )}
                    </div>
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => openEdit(item)}
                        title="编辑"
                        className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-orange-200 bg-white text-slate-500 transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-600"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => onDelete(item)}
                        disabled={deletingId === item.id}
                        title="删除"
                        className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-orange-200 bg-white text-slate-500 transition hover:border-red-300 hover:bg-red-50 hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {deletingId === item.id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Trash2 className="h-3.5 w-3.5" />
                        )}
                      </button>
                    </div>
                  </div>

                  {/* 正文 */}
                  <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-700">
                    {item.content}
                  </p>

                  {/* 图片 */}
                  {item.image_url && (
                    <img
                      src={`${API_ROOT}${item.image_url}`}
                      alt="日记图片"
                      loading="lazy"
                      className="mt-3 max-h-64 w-auto max-w-full rounded-xl border border-orange-100 object-cover"
                    />
                  )}

                  {/* 底部：健康评分 + 备注 */}
                  {(item.health_score !== null || item.note) && (
                    <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-orange-50 pt-3">
                      {item.health_score !== null && (
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-slate-500">健康评分</span>
                          <ScoreBadge score={item.health_score} />
                          <div className="h-1.5 w-24 overflow-hidden rounded-full bg-slate-100">
                            <div
                              className={`h-full rounded-full ${scoreBarClass(item.health_score)}`}
                              style={{ width: `${item.health_score}%` }}
                            />
                          </div>
                        </div>
                      )}
                      {item.note && (
                        <span className="text-xs text-slate-500">
                          备注：<span className="text-slate-600">{item.note}</span>
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 新建 / 编辑弹窗 */}
      {modalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm"
          onClick={closeModal}
        >
          <div
            className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-orange-100 px-5 py-3.5">
              <h2 className="text-base font-semibold text-slate-800">
                {editing ? '编辑日记' : '写日记'}
              </h2>
              <button
                onClick={closeModal}
                disabled={submitting || uploading}
                className="rounded-lg p-1 text-slate-400 hover:bg-orange-50 hover:text-slate-600 disabled:opacity-40"
                aria-label="关闭"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-4 px-5 py-4">
              {/* 正文 */}
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  正文 <span className="text-red-500">*</span>
                </label>
                <textarea
                  value={form.content}
                  onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
                  rows={5}
                  placeholder="今天猫咪怎么样…"
                  className={inputCls}
                />
              </div>

              {/* 日期 + 设备号 */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">日期</label>
                  <input
                    type="date"
                    value={form.diary_date}
                    onChange={(e) => setForm((f) => ({ ...f, diary_date: e.target.value }))}
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    设备号（可选）
                  </label>
                  <input
                    value={form.device_id}
                    onChange={(e) => setForm((f) => ({ ...f, device_id: e.target.value }))}
                    placeholder="device_id"
                    className={inputCls}
                  />
                </div>
              </div>

              {/* 心情：预设标签 + 自由文本 */}
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">心情（可选）</label>
                <div className="flex flex-wrap gap-2">
                  {MOOD_PRESETS.map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setForm((f) => ({ ...f, mood: f.mood === m ? '' : m }))}
                      className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                        form.mood === m
                          ? moodClass(m) + ' ring-2 ring-offset-1 ring-brand-200'
                          : 'border border-orange-200 bg-white text-slate-500 hover:bg-orange-50'
                      }`}
                    >
                      {moodLabel(m)}
                    </button>
                  ))}
                  <input
                    value={form.mood}
                    onChange={(e) => setForm((f) => ({ ...f, mood: e.target.value }))}
                    placeholder="或自定义心情"
                    className="w-36 rounded-full border border-orange-200 px-3 py-1 text-xs focus:border-brand-500 focus:outline-none"
                  />
                </div>
              </div>

              {/* 健康评分 */}
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  健康评分（可选，0-100）
                </label>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={form.health_score}
                  onChange={(e) => setForm((f) => ({ ...f, health_score: e.target.value }))}
                  placeholder="如 85"
                  className="w-36 rounded-xl border border-orange-200 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
                />
              </div>

              {/* 备注 */}
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">备注（可选）</label>
                <textarea
                  value={form.note}
                  onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))}
                  rows={2}
                  placeholder="额外想记的事…"
                  className={inputCls}
                />
              </div>

              {/* 图片：先上传拿 image_url，提交时一并带上 */}
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  图片（可选，先上传再保存）
                </label>
                <div className="flex flex-wrap items-center gap-3">
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-orange-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-orange-50">
                    {uploading ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <ImageIcon className="h-3.5 w-3.5" />
                    )}
                    {uploading ? '上传中…' : '选择图片'}
                    <input
                      type="file"
                      accept="image/*"
                      onChange={onPickImage}
                      disabled={uploading}
                      className="hidden"
                    />
                  </label>
                  {form.image_url ? (
                    <div className="flex items-center gap-2">
                      <img
                        src={`${API_ROOT}${form.image_url}`}
                        alt="预览"
                        className="h-14 w-14 rounded-lg border border-orange-100 object-cover"
                      />
                      <button
                        type="button"
                        onClick={() => setForm((f) => ({ ...f, image_url: '' }))}
                        className="rounded-lg border border-red-200 px-2 py-1 text-xs text-red-600 hover:bg-red-50"
                      >
                        移除
                      </button>
                    </div>
                  ) : (
                    <span className="text-xs text-slate-400">未选择图片</span>
                  )}
                </div>
              </div>
            </div>

            {/* 底部操作 */}
            <div className="flex justify-end gap-2 border-t border-orange-100 px-5 py-3">
              <button
                onClick={closeModal}
                disabled={submitting || uploading}
                className="rounded-xl border border-orange-200 px-4 py-2 text-sm text-slate-600 hover:bg-orange-50 disabled:opacity-40"
              >
                取消
              </button>
              <button
                onClick={onSubmit}
                disabled={submitting || uploading}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                {editing ? '保存修改' : '创建日记'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
