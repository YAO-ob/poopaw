import { useCallback, useEffect, useRef, useState } from 'react'
import { Upload, Loader2, Image as ImageIcon } from 'lucide-react'
import { uploadAnalysis, getAnalysis } from '../api/endpoints'
import type { AnalysisDetail } from '../api/types'
import { ApiError } from '../api/client'
import { toast } from '../components/Toast'
import AnalysisDetailView from '../components/AnalysisDetailView'
import { Loading } from '../components/State'
import { useCatDeviceId } from '../store/CatContext'

const POLL_INTERVAL_MS = 1500

export default function RealtimeAnalysis() {
  const [deviceId, setDeviceId] = useCatDeviceId()
  const [weight, setWeight] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [polling, setPolling] = useState(false)
  const [detail, setDetail] = useState<AnalysisDetail | null>(null)
  const [analysisId, setAnalysisId] = useState<string | null>(null)
  const timerRef = useRef<number | null>(null)

  const stopPoll = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }
  }, [])

  const poll = useCallback(
    async (id: string) => {
      try {
        const d = await getAnalysis(id)
        setDetail(d)
        if (d.status === 'completed' || d.status === 'failed') {
          setPolling(false)
          if (d.status === 'completed') toast.success('分析完成')
          else toast.error('分析失败，请查看失败原因')
          return
        }
        timerRef.current = window.setTimeout(() => poll(id), POLL_INTERVAL_MS)
      } catch (e) {
        setPolling(false)
        toast.error(e instanceof ApiError ? e.message : '查询分析结果失败')
      }
    },
    [],
  )

  // 卸载时清理定时器
  useEffect(() => () => stopPoll(), [stopPoll])

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    if (f) setFile(f)
  }

  const handleUpload = async () => {
    if (!file) {
      toast.warning('请先选择一张图片')
      return
    }
    if (!deviceId.trim()) {
      toast.warning('请填写设备编号')
      return
    }
    stopPoll()
    setDetail(null)
    setAnalysisId(null)
    setUploading(true)
    try {
      const weightNum = weight.trim() === '' ? undefined : Number(weight)
      if (weight.trim() !== '' && (isNaN(weightNum!) || weightNum! < 0)) {
        toast.warning('重量必须是非负数字')
        setUploading(false)
        return
      }
      const res = await uploadAnalysis({
        file,
        device_id: deviceId.trim(),
        timestamp: Date.now(),
        weight_g: weightNum,
      })
      setAnalysisId(res.analysis_id)
      toast.info(`已提交，开始分析：${res.analysis_id.slice(0, 8)}…`)
      setPolling(true)
      poll(res.analysis_id)
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : '上传失败')
    } finally {
      setUploading(false)
    }
  }

  const isTerminal =
    detail && (detail.status === 'completed' || detail.status === 'failed')
  const showLoading = polling && !isTerminal

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-800">实时分析</h1>
        <p className="mt-1 text-sm text-slate-500">
          上传猫砂盆图片，调用 AI 分析并轮询结果（POST /api/upload → GET /api/analysis
          {'{'}id{'}'}）。
        </p>
      </div>

      {/* 上传表单 */}
      <div className="rounded-2xl border border-orange-100 bg-white p-5 shadow-sm shadow-orange-100/40">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              设备编号 device_id <span className="text-red-500">*</span>
            </label>
            <input
              value={deviceId}
              onChange={(e) => setDeviceId(e.target.value)}
              className="w-full rounded-xl border border-orange-200 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
              placeholder="如 LITTER-001"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              重量 weight_g（克，可选）
            </label>
            <input
              value={weight}
              onChange={(e) => setWeight(e.target.value)}
              inputMode="decimal"
              className="w-full rounded-xl border border-orange-200 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
              placeholder="如 42.5"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              采集时间 timestamp
            </label>
            <div className="flex h-[38px] items-center rounded-xl border border-orange-100 bg-orange-50/40 px-3 text-xs text-slate-500">
              自动取当前时间（Unix 毫秒）
            </div>
          </div>
        </div>

        <div className="mt-4 flex flex-col items-start gap-4 sm:flex-row sm:items-center">
          <label className="flex cursor-pointer items-center gap-2 rounded-xl border border-orange-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-orange-50/50">
            <ImageIcon className="h-4 w-4" />
            选择图片
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={handleFileChange}
              className="hidden"
            />
          </label>
          {file && (
            <span className="break-all text-xs text-slate-500">
              {file.name}（{(file.size / 1024).toFixed(1)} KB）
            </span>
          )}
          <button
            onClick={handleUpload}
            disabled={uploading || polling}
            className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {uploading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Upload className="h-4 w-4" />
            )}
            {uploading ? '上传中…' : polling ? '分析中…' : '上传并分析'}
          </button>
        </div>
      </div>

      {/* 结果区 */}
      <div className="rounded-2xl border border-orange-100 bg-white p-5 shadow-sm shadow-orange-100/40">
        {!detail && !showLoading && (
          <p className="py-8 text-center text-sm text-slate-400">
            上传图片后将在此展示分析结果
          </p>
        )}

        {showLoading && (
          <div className="py-10">
            <Loading label={detail ? `分析中（${detail.status}）…` : '提交成功，等待分析…'} />
            {analysisId && (
              <p className="mt-2 text-center font-mono text-xs text-slate-400">
                analysis_id: {analysisId}
              </p>
            )}
          </div>
        )}

        {detail && <AnalysisDetailView detail={detail} />}
      </div>
    </div>
  )
}
