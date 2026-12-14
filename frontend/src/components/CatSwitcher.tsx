import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronDown, Plus, Loader2 } from 'lucide-react'
import { useCat } from '../store/CatContext'
import CatAvatar from './CatAvatar'

/**
 * 顶部猫咪切换器：下拉列出所有猫（头像 + 名字 + 设备），点击切换；
 * 无档案时显示「+ 添加猫咪」引导跳 /cats。
 */
export default function CatSwitcher() {
  const { cats, currentCat, loadingCats, setCurrentCat } = useCat()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const navigate = useNavigate()

  // 点击外部 / Esc 关闭
  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const select = (catId: string) => {
    const cat = cats.find((c) => c.cat_id === catId)
    if (cat) setCurrentCat(cat)
    setOpen(false)
  }

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-2 rounded-xl border border-orange-200 bg-white px-2.5 py-1.5 text-sm shadow-sm transition hover:border-brand-300 hover:bg-orange-50/50"
      >
        {loadingCats && !currentCat ? (
          <Loader2 className="h-4 w-4 animate-spin text-slate-400" />
        ) : (
          <CatAvatar cat={currentCat} size={26} />
        )}
        <span className="max-w-[8rem] truncate font-medium text-slate-700">
          {currentCat ? currentCat.cat_name : '选择猫咪'}
        </span>
        <ChevronDown className={`h-4 w-4 text-slate-400 transition ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <div className="absolute right-0 z-50 mt-1.5 w-60 overflow-hidden rounded-xl border border-orange-100 bg-white py-1 shadow-lg shadow-orange-100/60">
          {cats.length === 0 ? (
            <button
              type="button"
              onClick={() => {
                setOpen(false)
                navigate('/cats')
              }}
              className="flex w-full items-center gap-2 px-3 py-2.5 text-sm text-brand-600 hover:bg-brand-50"
            >
              <Plus className="h-4 w-4" /> 添加猫咪档案
            </button>
          ) : (
            <>
              {cats.map((c) => {
                const active = currentCat?.cat_id === c.cat_id
                return (
                  <button
                    key={c.cat_id}
                    type="button"
                    onClick={() => select(c.cat_id)}
                    className={`flex w-full items-center gap-2.5 px-3 py-2 text-left transition ${
                      active ? 'bg-brand-50' : 'hover:bg-orange-50/50'
                    }`}
                  >
                    <CatAvatar cat={c} size={28} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-700">{c.cat_name}</p>
                      <p className="truncate font-mono text-[11px] text-slate-400">
                        {c.device_id ?? '未关联设备'}
                      </p>
                    </div>
                    {active && <span className="h-2 w-2 shrink-0 rounded-full bg-brand-500" />}
                  </button>
                )
              })}
              <div className="my-1 border-t border-orange-50" />
              <button
                type="button"
                onClick={() => {
                  setOpen(false)
                  navigate('/cats')
                }}
                className="flex w-full items-center gap-2 px-3 py-2 text-sm text-brand-600 hover:bg-brand-50"
              >
                <Plus className="h-4 w-4" /> 管理猫咪档案
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}
