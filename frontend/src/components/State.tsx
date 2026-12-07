import { Loader2, Inbox, AlertCircle, RefreshCw } from 'lucide-react'

export function Loading({ label = '加载中…' }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-16 text-slate-500">
      <Loader2 className="h-8 w-8 animate-spin text-brand-500" />
      <span className="text-sm">{label}</span>
    </div>
  )
}

export function Empty({
  message = '暂无数据',
  hint,
}: {
  message?: string
  hint?: string
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-16 text-slate-400">
      <Inbox className="h-10 w-10" />
      <p className="text-sm font-medium text-slate-500">{message}</p>
      {hint && <p className="text-xs">{hint}</p>}
    </div>
  )
}

export function ErrorBox({
  message,
  onRetry,
}: {
  message: string
  onRetry?: () => void
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-lg border border-red-100 bg-red-50/50 py-12 text-center">
      <AlertCircle className="h-8 w-8 text-red-500" />
      <p className="max-w-md text-sm text-red-700">{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-md border border-red-300 bg-white px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
        >
          <RefreshCw className="h-3.5 w-3.5" /> 重试
        </button>
      )}
    </div>
  )
}
