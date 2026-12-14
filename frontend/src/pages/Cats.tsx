import { useState } from 'react'
import type { ChangeEvent } from 'react'
import { Plus, Pencil, Trash2, X, Loader2, Image as ImageIcon, Cat as CatIcon } from 'lucide-react'
import {
  createCat,
  updateCat,
  deleteCat,
  uploadCatAvatar,
} from '../api/endpoints'
import type { CatCreate, CatOut, CatUpdate } from '../api/types'
import { ApiError } from '../api/client'
import { toast } from '../components/Toast'
import { Loading, Empty } from '../components/State'
import { useCat } from '../store/CatContext'
import CatAvatar from '../components/CatAvatar'

const GENDER_LABEL: Record<string, string> = {
  male: '公',
  female: '母',
  unknown: '未知',
}

function genderLabel(g: string | null): string {
  return g ? GENDER_LABEL[g] ?? g : '未设置'
}

interface CatForm {
  cat_name: string
  device_id: string
  age_months: string
  gender: string
  breed: string
  baseline_color: string
  baseline_shape: string
  baseline_weight_g: string
  notes: string
  avatar_url: string
}

const emptyForm = (): CatForm => ({
  cat_name: '',
  device_id: '',
  age_months: '',
  gender: '',
  breed: '',
  baseline_color: '',
  baseline_shape: '',
  baseline_weight_g: '',
  notes: '',
  avatar_url: '',
})

export default function Cats() {
  const { cats, currentCat, loadingCats, setCurrentCat, refreshCats } = useCat()

  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<CatOut | null>(null)
  const [form, setForm] = useState<CatForm>(emptyForm())
  const [uploading, setUploading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [deletingId, setDeletingId] = useState<string | null>(null)

  const openCreate = () => {
    setEditing(null)
    setForm(emptyForm())
    setModalOpen(true)
  }

  const openEdit = (c: CatOut) => {
    setEditing(c)
    setForm({
      cat_name: c.cat_name,
      device_id: c.device_id ?? '',
      age_months: c.age_months === null ? '' : String(c.age_months),
      gender: c.gender ?? '',
      breed: c.breed ?? '',
      baseline_color: c.baseline_color ?? '',
      baseline_shape: c.baseline_shape ?? '',
      baseline_weight_g: c.baseline_weight_g === null ? '' : String(c.baseline_weight_g),
      notes: c.notes ?? '',
      avatar_url: c.avatar_url ?? '',
    })
    setModalOpen(true)
  }

  const closeModal = () => {
    if (submitting || uploading) return
    setModalOpen(false)
  }

  const onPickAvatar = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const res = await uploadCatAvatar(file)
      setForm((f) => ({ ...f, avatar_url: res.avatar_url }))
      toast.success('头像上传成功')
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : '头像上传失败')
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const buildBody = (): CatCreate | CatUpdate => {
    const body: CatCreate = { cat_name: form.cat_name.trim() }
    if (form.device_id.trim()) body.device_id = form.device_id.trim()
    if (form.age_months.trim() !== '') {
      const n = Number(form.age_months)
      if (!Number.isNaN(n)) body.age_months = Math.max(0, Math.round(n))
    }
    if (form.gender) body.gender = form.gender
    if (form.breed.trim()) body.breed = form.breed.trim()
    if (form.baseline_color.trim()) body.baseline_color = form.baseline_color.trim()
    if (form.baseline_shape.trim()) body.baseline_shape = form.baseline_shape.trim()
    if (form.baseline_weight_g.trim() !== '') {
      const n = Number(form.baseline_weight_g)
      if (!Number.isNaN(n)) body.baseline_weight_g = Math.max(0, Math.round(n))
    }
    if (form.notes.trim()) body.notes = form.notes.trim()
    if (form.avatar_url) body.avatar_url = form.avatar_url
    return body
  }

  const onSubmit = async () => {
    if (!form.cat_name.trim()) {
      toast.error('请填写猫咪名字')
      return
    }
    setSubmitting(true)
    try {
      if (editing) {
        await updateCat(editing.cat_id, buildBody())
        toast.success('档案已更新')
      } else {
        const created = await createCat(buildBody() as CatCreate)
        toast.success('档案已创建')
        // 新建后自动设为当前猫
        setCurrentCat(created)
      }
      setModalOpen(false)
      refreshCats()
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : '保存失败')
    } finally {
      setSubmitting(false)
    }
  }

  const onDelete = async (c: CatOut) => {
    if (!window.confirm(`确定删除「${c.cat_name}」的档案吗？删除不影响已产生的检测记录。`)) {
      return
    }
    setDeletingId(c.cat_id)
    try {
      await deleteCat(c.cat_id)
      toast.success('档案已删除')
      refreshCats()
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
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-800">猫咪档案</h1>
          <p className="mt-1 text-sm text-slate-500">
            管理猫咪档案与关联设备（/api/cats，字段对齐 API.md 第 8 节）。
          </p>
        </div>
        <button
          onClick={openCreate}
          className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white shadow-sm shadow-orange-200 transition hover:bg-brand-600"
        >
          <Plus className="h-4 w-4" /> 添加猫咪
        </button>
      </div>

      {loadingCats ? (
        <Loading label="加载猫咪档案…" />
      ) : cats.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-orange-200 bg-white/60 p-12 text-center">
          <CatIcon className="mx-auto h-12 w-12 text-brand-300" />
          <p className="mt-3 text-base font-medium text-slate-600">还没有猫咪档案</p>
          <p className="mt-1 text-sm text-slate-400">添加第一只猫咪，关联设备后即可全局切换</p>
          <button
            onClick={openCreate}
            className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white hover:bg-brand-600"
          >
            <Plus className="h-4 w-4" /> 添加猫咪
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {cats.map((c) => {
            const isCurrent = currentCat?.cat_id === c.cat_id
            return (
              <div
                key={c.cat_id}
                className={`rounded-2xl border bg-white p-4 shadow-sm transition hover:shadow-md ${
                  isCurrent ? 'border-brand-300 ring-2 ring-brand-100' : 'border-orange-100'
                }`}
              >
                <div className="flex items-start gap-3">
                  <CatAvatar cat={c} size={52} />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <h3 className="truncate text-base font-semibold text-slate-800">
                        {c.cat_name}
                      </h3>
                      {isCurrent && (
                        <span className="rounded-full bg-brand-100 px-2 py-0.5 text-[10px] font-medium text-brand-700">
                          当前
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {[c.breed, genderLabel(c.gender), c.age_months !== null ? `${c.age_months} 月龄` : null]
                        .filter(Boolean)
                        .join(' · ') || '信息待补充'}
                    </p>
                    <p className="mt-0.5 truncate font-mono text-[11px] text-slate-400">
                      {c.device_id ?? '未关联设备'}
                    </p>
                  </div>
                </div>

                {(c.baseline_color || c.baseline_shape || c.baseline_weight_g !== null) && (
                  <div className="mt-3 flex flex-wrap gap-1.5 border-t border-orange-50 pt-3">
                    {c.baseline_color && (
                      <span className="rounded-full bg-orange-50 px-2 py-0.5 text-[11px] text-orange-700">
                        基线颜色：{c.baseline_color}
                      </span>
                    )}
                    {c.baseline_shape && (
                      <span className="rounded-full bg-orange-50 px-2 py-0.5 text-[11px] text-orange-700">
                        基线性状：{c.baseline_shape}
                      </span>
                    )}
                    {c.baseline_weight_g !== null && (
                      <span className="rounded-full bg-orange-50 px-2 py-0.5 text-[11px] text-orange-700">
                        基线体重：{c.baseline_weight_g} g
                      </span>
                    )}
                  </div>
                )}

                {c.notes && (
                  <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-slate-500">
                    {c.notes}
                  </p>
                )}

                <div className="mt-3 flex items-center justify-between border-t border-orange-50 pt-3">
                  {!isCurrent ? (
                    <button
                      onClick={() => setCurrentCat(c)}
                      className="text-xs font-medium text-brand-600 hover:text-brand-700"
                    >
                      设为当前
                    </button>
                  ) : (
                    <span className="text-xs text-slate-400">当前猫咪</span>
                  )}
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => openEdit(c)}
                      title="编辑"
                      className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-orange-200 bg-white text-slate-500 transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-600"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => onDelete(c)}
                      disabled={deletingId === c.cat_id}
                      title="删除"
                      className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-orange-200 bg-white text-slate-500 transition hover:border-red-300 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                    >
                      {deletingId === c.cat_id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="h-3.5 w-3.5" />
                      )}
                    </button>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}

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
                {editing ? '编辑猫咪档案' : '添加猫咪'}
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
              {/* 头像 */}
              <div className="flex items-center gap-4">
                <CatAvatar cat={form.avatar_url ? { avatar_url: form.avatar_url } : null} size={64} />
                <div>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-orange-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-orange-50">
                    {uploading ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <ImageIcon className="h-3.5 w-3.5" />
                    )}
                    {uploading ? '上传中…' : form.avatar_url ? '更换头像' : '上传头像'}
                    <input
                      type="file"
                      accept="image/*"
                      onChange={onPickAvatar}
                      disabled={uploading}
                      className="hidden"
                    />
                  </label>
                  {form.avatar_url && (
                    <button
                      type="button"
                      onClick={() => setForm((f) => ({ ...f, avatar_url: '' }))}
                      className="ml-2 text-xs text-red-500 hover:underline"
                    >
                      移除
                    </button>
                  )}
                </div>
              </div>

              {/* 名字 + 设备 */}
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">
                    名字 <span className="text-red-500">*</span>
                  </label>
                  <input
                    value={form.cat_name}
                    onChange={(e) => setForm((f) => ({ ...f, cat_name: e.target.value }))}
                    maxLength={32}
                    placeholder="如 橘座"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">关联设备</label>
                  <input
                    value={form.device_id}
                    onChange={(e) => setForm((f) => ({ ...f, device_id: e.target.value }))}
                    placeholder="如 LITTER-001"
                    className={inputCls}
                  />
                </div>
              </div>

              {/* 月龄 + 性别 + 品种 */}
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">月龄</label>
                  <input
                    type="number"
                    min={0}
                    value={form.age_months}
                    onChange={(e) => setForm((f) => ({ ...f, age_months: e.target.value }))}
                    placeholder="如 24"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">性别</label>
                  <select
                    value={form.gender}
                    onChange={(e) => setForm((f) => ({ ...f, gender: e.target.value }))}
                    className={inputCls}
                  >
                    <option value="">未设置</option>
                    <option value="male">公</option>
                    <option value="female">母</option>
                    <option value="unknown">未知</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-600">品种</label>
                  <input
                    value={form.breed}
                    onChange={(e) => setForm((f) => ({ ...f, breed: e.target.value }))}
                    maxLength={32}
                    placeholder="如 中华田园"
                    className={inputCls}
                  />
                </div>
              </div>

              {/* 基线：颜色 / 性状 / 体重 */}
              <div>
                <p className="mb-2 text-xs font-medium text-slate-600">基线（健康参考，可选）</p>
                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-500">基线颜色</label>
                    <input
                      value={form.baseline_color}
                      onChange={(e) => setForm((f) => ({ ...f, baseline_color: e.target.value }))}
                      maxLength={16}
                      placeholder="如 brown"
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-500">基线性状</label>
                    <input
                      value={form.baseline_shape}
                      onChange={(e) => setForm((f) => ({ ...f, baseline_shape: e.target.value }))}
                      maxLength={16}
                      placeholder="如 normal"
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-500">基线体重(g)</label>
                    <input
                      type="number"
                      min={0}
                      value={form.baseline_weight_g}
                      onChange={(e) => setForm((f) => ({ ...f, baseline_weight_g: e.target.value }))}
                      placeholder="如 42"
                      className={inputCls}
                    />
                  </div>
                </div>
              </div>

              {/* 备注 */}
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">备注</label>
                <textarea
                  value={form.notes}
                  onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))}
                  rows={2}
                  maxLength={1000}
                  placeholder="额外想记的事…"
                  className={inputCls}
                />
              </div>
            </div>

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
                {editing ? '保存修改' : '创建档案'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
