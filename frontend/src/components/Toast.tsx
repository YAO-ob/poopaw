/**
 * 轻量全局 Toast：外部存储 + Provider 渲染。
 * 任何模块（组件或非组件）都可调用 toast.success/error/info/warning。
 */
import { useEffect, useState } from 'react'
import { CheckCircle2, AlertCircle, Info, AlertTriangle, X } from 'lucide-react'

export type ToastType = 'success' | 'error' | 'info' | 'warning'

interface ToastItem {
  id: number
  type: ToastType
  message: string
}

let toasts: ToastItem[] = []
let seq = 0
const listeners: Array<(t: ToastItem[]) => void> = []

function emit() {
  listeners.forEach((l) => l([...toasts]))
}

export const toast = {
  push(type: ToastType, message: string, duration = 3500) {
    const id = ++seq
    toasts = [...toasts, { id, type, message }]
    emit()
    if (duration > 0) {
      window.setTimeout(() => toast.remove(id), duration)
    }
    return id
  },
  success: (m: string) => toast.push('success', m),
  error: (m: string) => toast.push('error', m),
  info: (m: string) => toast.push('info', m),
  warning: (m: string) => toast.push('warning', m),
  remove(id: number) {
    toasts = toasts.filter((t) => t.id !== id)
    emit()
  },
  subscribe(l: (t: ToastItem[]) => void) {
    listeners.push(l)
    l([...toasts])
    return () => {
      const i = listeners.indexOf(l)
      if (i >= 0) listeners.splice(i, 1)
    }
  },
}

const ICONS: Record<ToastType, typeof Info> = {
  success: CheckCircle2,
  error: AlertCircle,
  info: Info,
  warning: AlertTriangle,
}

const STYLES: Record<ToastType, string> = {
  success: 'border-green-200 bg-green-50 text-green-800',
  error: 'border-red-200 bg-red-50 text-red-800',
  info: 'border-orange-200 bg-orange-50 text-orange-800',
  warning: 'border-amber-200 bg-amber-50 text-amber-800',
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])

  useEffect(() => toast.subscribe(setItems), [])

  return (
    <>
      {children}
      <div className="pointer-events-none fixed right-4 top-4 z-[100] flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2">
        {items.map((t) => {
          const Icon = ICONS[t.type]
          return (
            <div
              key={t.id}
              className={`pointer-events-auto flex items-start gap-2 rounded-xl border px-3 py-2.5 text-sm shadow-md ${STYLES[t.type]}`}
              role="alert"
            >
              <Icon className="mt-0.5 h-4 w-4 shrink-0" />
              <span className="flex-1 break-all">{t.message}</span>
              <button
                onClick={() => toast.remove(t.id)}
                className="shrink-0 opacity-60 hover:opacity-100"
                aria-label="关闭"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )
        })}
      </div>
    </>
  )
}
