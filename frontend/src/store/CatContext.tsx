/**
 * 全局「当前猫咪」状态：React Context + localStorage 持久化（不引入 zustand 等新依赖）。
 *
 * - 启动时读 localStorage，否则取列表第一只；无档案则为 null。
 * - 切换猫时同步 GET /api/cats/by-device/{device_id} 拿完整档案（含基线），供趋势页用。
 * - 各消费页通过 useCatDeviceId() 拿到默认跟随当前猫的 device_id，可作为手动覆盖的受控值。
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import type { CatOut } from '../api/types'
import { listCats, getCatByDevice } from '../api/endpoints'

const STORAGE_KEY = 'poopaw.currentCat.v1'

interface CatContextValue {
  /** 全部猫咪档案（GET /api/cats） */
  cats: CatOut[]
  /** 当前选中的猫，含基线字段 */
  currentCat: CatOut | null
  /** 首次加载列表中 */
  loadingCats: boolean
  /** 切换当前猫；传 null 清除选择 */
  setCurrentCat: (cat: CatOut | null) => void
  /** 刷新档案列表（档案增删改后调用），并保持当前选中项同步 */
  refreshCats: () => Promise<void>
}

const CatContext = createContext<CatContextValue | null>(null)

function readStored(): CatOut | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw)
    if (parsed && typeof parsed.cat_id === 'string') return parsed as CatOut
    return null
  } catch {
    return null
  }
}

function writeStored(cat: CatOut | null) {
  try {
    if (cat) localStorage.setItem(STORAGE_KEY, JSON.stringify(cat))
    else localStorage.removeItem(STORAGE_KEY)
  } catch {
    /* localStorage 不可用时静默忽略 */
  }
}

export function CatProvider({ children }: { children: ReactNode }) {
  const [cats, setCats] = useState<CatOut[]>([])
  // 初始值从 localStorage 读，避免首屏闪烁
  const [currentCat, setCurrentCatState] = useState<CatOut | null>(() => readStored())
  const [loadingCats, setLoadingCats] = useState(true)

  /** 按 device_id 拉完整档案（含基线），仅当当前选中仍是该设备时才覆盖 */
  const refreshByDevice = useCallback(async (deviceId: string) => {
    try {
      const profile = await getCatByDevice(deviceId)
      if (!profile) return
      setCurrentCatState((prev) =>
        prev && prev.device_id === deviceId ? profile : prev,
      )
    } catch {
      /* by-device 失败不影响当前选择 */
    }
  }, [])

  const refreshCats = useCallback(async () => {
    try {
      const list = await listCats()
      setCats(list)
      setCurrentCatState((prev) => {
        if (list.length === 0) return null
        return prev ? list.find((c) => c.cat_id === prev.cat_id) ?? list[0] : list[0]
      })
    } catch {
      /* 列表加载失败保持现状 */
    }
  }, [])

  // 首次挂载：拉列表 + 解析本地存储，确定当前猫
  useEffect(() => {
    let mounted = true
    ;(async () => {
      setLoadingCats(true)
      try {
        const list = await listCats()
        if (!mounted) return
        setCats(list)
        const stored = readStored()
        let chosen: CatOut | null = null
        if (stored) {
          chosen = list.find((c) => c.cat_id === stored.cat_id) ?? null
          if (!chosen && list.length > 0) chosen = list[0]
        } else if (list.length > 0) {
          chosen = list[0]
        }
        setCurrentCatState(chosen)
        // 切到该猫后补拉完整档案（含基线）
        if (chosen?.device_id) refreshByDevice(chosen.device_id)
      } catch {
        /* 列表失败：保留 localStorage 中的当前猫（若有） */
      } finally {
        if (mounted) setLoadingCats(false)
      }
    })()
    return () => {
      mounted = false
    }
  }, [refreshByDevice])

  // 当前猫变化时持久化（纯写，不改 state，不会循环）
  useEffect(() => {
    writeStored(currentCat)
  }, [currentCat])

  const setCurrentCat = useCallback(
    (cat: CatOut | null) => {
      setCurrentCatState(cat)
      if (cat?.device_id) refreshByDevice(cat.device_id)
    },
    [refreshByDevice],
  )

  const value: CatContextValue = {
    cats,
    currentCat,
    loadingCats,
    setCurrentCat,
    refreshCats,
  }

  return <CatContext.Provider value={value}>{children}</CatContext.Provider>
}

export function useCat(): CatContextValue {
  const ctx = useContext(CatContext)
  if (!ctx) throw new Error('useCat 必须在 <CatProvider> 内使用')
  return ctx
}

/**
 * 消费页用：返回一个跟随当前猫 device_id 的受控状态。
 * 切换猫会自动同步（并触发该页依赖 deviceId 的取数 effect 刷新）；
 * 用户在输入框里手动修改作为「手动覆盖」，直到下一次切猫。
 */
export function useCatDeviceId(): [string, (v: string) => void] {
  const { currentCat } = useCat()
  const catDevice = currentCat?.device_id ?? ''
  const [deviceId, setDeviceId] = useState<string>(catDevice)
  useEffect(() => {
    setDeviceId(catDevice)
  }, [catDevice])
  return [deviceId, setDeviceId]
}
