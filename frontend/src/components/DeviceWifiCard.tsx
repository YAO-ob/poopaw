/**
 * 设备 WiFi 配置卡片（「系统设置」页）。
 *
 * 数据链路：本组件 → 后端 /api/settings/wifi* → mDNS 发现 ESP32 → 设备 /api/device/wifi/*
 * 限制：设备必须已连在同一个局域网；设备离线（首次配网/换到连不上的 WiFi）时，
 * 本卡片只给出提示，需用手机连接设备热点 Poopaw-Setup 打开 http://192.168.4.1 兜底。
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  Lock,
  RefreshCw,
  Save,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { getDeviceWifiStatus, saveDeviceWifi, scanDeviceWifi } from '../api/endpoints'
import type { DeviceWifiStatus, WifiNetwork } from '../api/types'
import { ApiError } from '../api/client'

/** 信号强度分档（对应 4 格信号条） */
function barsFor(rssi: number | null | undefined): number {
  const v = typeof rssi === 'number' ? rssi : -100
  if (v >= -55) return 4
  if (v >= -67) return 3
  if (v >= -78) return 2
  return 1
}

/** 与设备端/后端一致：留空（开放网络）或 8-63 位，或 64 位十六进制 */
function passwordLooksValid(pw: string): boolean {
  if (pw.length === 0) return true
  if (pw.length >= 8 && pw.length <= 63) return true
  if (pw.length === 64) return /^[0-9a-fA-F]{64}$/.test(pw)
  return false
}

/** UTF-8 字节长度（SSID 最长 32 字节，中文一字约 3 字节） */
function utf8Length(text: string): number {
  try {
    return new TextEncoder().encode(text).length
  } catch {
    return text.length
  }
}

const inputCls =
  'w-full rounded-xl border border-orange-200 bg-white px-3 py-2 text-sm text-slate-700 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 disabled:cursor-not-allowed disabled:bg-slate-50'

export default function DeviceWifiCard() {
  const [status, setStatus] = useState<DeviceWifiStatus | null>(null)
  const [statusLoading, setStatusLoading] = useState(true)
  const [statusError, setStatusError] = useState<string | null>(null)

  const [networks, setNetworks] = useState<WifiNetwork[]>([])
  const [scanning, setScanning] = useState(false)
  const [scanError, setScanError] = useState<string | null>(null)

  const [ssid, setSsid] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)

  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saveMessage, setSaveMessage] = useState<string | null>(null)
  const [restarting, setRestarting] = useState(false)

  const mounted = useRef(true)
  const pollTimer = useRef<number | null>(null)
  const pollCancelled = useRef(false)

  const clearPoll = useCallback(() => {
    pollCancelled.current = true
    if (pollTimer.current !== null) {
      window.clearTimeout(pollTimer.current)
      pollTimer.current = null
    }
  }, [])

  const loadStatus = useCallback(async (silent = false) => {
    if (!silent) {
      setStatusLoading(true)
      setStatusError(null)
    }
    try {
      const s = await getDeviceWifiStatus()
      if (!mounted.current) return
      setStatus(s)
      setStatusError(null)
    } catch (e) {
      if (!mounted.current) return
      if (!silent) {
        setStatus(null)
        setStatusError(e instanceof ApiError ? e.message : '查询设备状态失败')
      }
    } finally {
      if (mounted.current && !silent) setStatusLoading(false)
    }
  }, [])

  useEffect(() => {
    mounted.current = true
    loadStatus()
    return () => {
      mounted.current = false
      clearPoll()
    }
  }, [loadStatus, clearPoll])

  /** 保存成功后轮询设备状态，直到设备重启并重新上线（或超时） */
  const watchReconnect = (expectedSsid: string) => {
    clearPoll()
    pollCancelled.current = false
    setRestarting(true)
    let attempts = 0
    const maxAttempts = 16
    const tick = async () => {
      if (pollCancelled.current) return
      attempts += 1
      try {
        const s = await getDeviceWifiStatus()
        if (pollCancelled.current) return
        setStatus(s)
        if (s.online) {
          setRestarting(false)
          setStatusLoading(false)
          setSaveMessage(`设备已重新上线，当前 WiFi：${s.ssid || expectedSsid}`)
          return
        }
      } catch {
        /* 设备重启期间查询失败属于正常现象，继续等待 */
      }
      if (attempts < maxAttempts) {
        pollTimer.current = window.setTimeout(tick, 3000)
      } else {
        setRestarting(false)
        setSaveError(
          '设备仍未重新上线：请检查 WiFi 密码/信号；若设备已进入配网模式，请让手机连接 Poopaw-Setup 热点并打开 http://192.168.4.1。',
        )
      }
    }
    pollTimer.current = window.setTimeout(tick, 6000)
  }

  const onScan = async () => {
    if (scanning || saving || restarting) return
    setScanning(true)
    setScanError(null)
    setSaveError(null)
    try {
      const res = await scanDeviceWifi()
      if (!mounted.current) return
      const list = res.networks ?? []
      setNetworks(list)
      if (list.length === 0) setScanError('未扫描到 WiFi，请靠近路由器后重试')
    } catch (e) {
      if (!mounted.current) return
      setScanError(e instanceof ApiError ? e.message : '扫描失败，请稍后重试')
    } finally {
      if (mounted.current) setScanning(false)
    }
  }

  const onSave = async () => {
    if (saving || restarting) return
    setSaveError(null)
    setSaveMessage(null)
    if (!ssid) {
      setSaveError('请先扫描并选择一个 WiFi，或手动输入 WiFi 名称')
      return
    }
    if (utf8Length(ssid) > 32) {
      setSaveError('SSID 不能超过 32 字节（中文一字约 3 字节）')
      return
    }
    if (!passwordLooksValid(password)) {
      setSaveError('密码应为 8-63 位（或 64 位十六进制）；开放网络请留空')
      return
    }
    setSaving(true)
    try {
      const res = await saveDeviceWifi({ ssid, password })
      if (!mounted.current) return
      setPassword('')
      setSaveMessage(res.message || '配置已保存，正在重启连接')
      setSaving(false)
      watchReconnect(ssid)
    } catch (e) {
      if (!mounted.current) return
      setSaving(false)
      setSaveError(e instanceof ApiError ? e.message : '保存失败，请稍后重试')
    }
  }

  const online = !!status?.online
  const busy = scanning || saving || restarting

  return (
    <section className="rounded-2xl border border-orange-100 bg-white p-5 shadow-sm shadow-orange-100/40">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Wifi className="h-5 w-5 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-800">设备 WiFi</h2>
          <span className="text-[11px] text-slate-400">
            设备在线时由后端经局域网下发，写入设备 Flash（NVS）
          </span>
        </div>
        <button
          type="button"
          onClick={() => loadStatus()}
          disabled={statusLoading || restarting}
          className="inline-flex items-center gap-1 rounded-xl border border-orange-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:bg-orange-50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {statusLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          刷新状态
        </button>
      </div>

      {statusError && (
        <div className="mb-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          查询设备状态失败：{statusError}
        </div>
      )}

      {statusLoading && !status ? (
        <div className="flex items-center gap-2 rounded-xl border border-orange-100 bg-orange-50/40 px-4 py-3 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" /> 正在查询设备状态…
        </div>
      ) : restarting ? (
        <div className="mb-3 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
          <div className="flex items-center gap-2 font-semibold">
            <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
            {saveMessage || '配置已保存，正在重启连接'}
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-sky-700">
            设备正在重启并连接新 WiFi，请稍候（约 10–40 秒，取决于设备启动与 NTP 同步）。页面会自动检测设备是否重新上线。
          </p>
          <button
            type="button"
            onClick={() => {
              clearPoll()
              setRestarting(false)
              loadStatus()
            }}
            className="mt-2 rounded-lg border border-sky-200 bg-white px-3 py-1 text-xs font-medium text-sky-700 transition hover:bg-sky-100"
          >
            停止等待并刷新
          </button>
        </div>
      ) : online ? (
        <div className="mb-3 space-y-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            <span className="font-semibold">设备在线</span>
            {status?.ssid && (
              <>
                · 当前 WiFi <span className="font-mono font-medium">{status.ssid}</span>
              </>
            )}
            {typeof status?.rssi === 'number' && <>· 信号 {status.rssi} dBm</>}
            {status?.ip && (
              <>
                · IP <span className="font-mono">{status.ip}</span>
              </>
            )}
          </div>
          <div className="text-xs text-emerald-700/80">
            {status?.saved
              ? '当前 WiFi 配置已保存在设备 Flash（NVS），断电重启不丢失。'
              : '当前使用编译默认 WiFi，尚未存入设备 Flash；在此保存一次后会持久化到设备。'}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <div className="flex items-center gap-2 font-semibold">
            <WifiOff className="h-4 w-4 shrink-0" /> 设备离线，监测页暂时无法给设备下发 WiFi 配置
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-amber-700">
            首次配网或换到当前连不上的 WiFi 时，请用手机连接设备热点{' '}
            <span className="font-mono font-medium">Poopaw-Setup</span>（无密码），浏览器打开{' '}
            <span className="font-mono font-medium">http://192.168.4.1</span> 完成本地配网。配网成功后设备会自动重启并连网，再回到本页刷新状态。
          </p>
        </div>
      )}

      {saveMessage && !restarting && (
        <div className="mb-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800">
          <CheckCircle2 className="mr-1.5 inline h-4 w-4" />
          {saveMessage}
        </div>
      )}
      {saveError && (
        <div className="mb-3 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {saveError}
        </div>
      )}

      {online && !restarting && (
        <div className="space-y-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={onScan}
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white shadow-sm shadow-orange-200 transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {scanning ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
                {scanning ? '正在扫描（约 10 秒）…' : '扫描周围 WiFi'}
              </button>
              <span className="text-[11px] text-slate-400">扫描时设备会短暂重连当前 WiFi，属正常现象</span>
            </div>
            {scanError && <p className="mt-2 text-sm text-red-600">{scanError}</p>}
            {networks.length > 0 && (
              <ul className="mt-3 max-h-64 divide-y divide-orange-50 overflow-y-auto rounded-xl border border-orange-100">
                {networks.map((net) => {
                  const active = ssid === net.ssid
                  const level = barsFor(net.rssi)
                  return (
                    <li key={net.ssid}>
                      <button
                        type="button"
                        onClick={() => {
                          if (ssid !== net.ssid) setPassword('')
                          setSsid(net.ssid)
                          setSaveError(null)
                          setSaveMessage(null)
                        }}
                        disabled={busy}
                        className={`flex w-full flex-col gap-1 px-4 py-2.5 text-left transition hover:bg-orange-50/60 disabled:cursor-not-allowed ${
                          active ? 'bg-brand-50' : ''
                        }`}
                      >
                        <span className="break-all text-sm font-medium text-slate-700">{net.ssid}</span>
                        <span className="flex items-center gap-2 text-xs text-slate-400">
                          <span className="inline-flex items-end gap-0.5" aria-hidden="true">
                            {[0, 1, 2, 3].map((i) => (
                              <i
                                key={i}
                                className={`block w-[3px] rounded-sm ${i < level ? 'bg-brand-500' : 'bg-slate-200'}`}
                                style={{ height: 4 + i * 2.5 }}
                              />
                            ))}
                          </span>
                          <span>{net.rssi} dBm</span>
                          <span
                            className={`ml-auto inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] ${
                              net.secure ? 'bg-amber-50 text-amber-700' : 'bg-emerald-50 text-emerald-700'
                            }`}
                          >
                            {net.secure ? (
                              <>
                                <Lock className="h-3 w-3" /> 已加密
                              </>
                            ) : (
                              '开放网络'
                            )}
                          </span>
                        </span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500" htmlFor="device-wifi-ssid">
                WiFi 名称（SSID）
              </label>
              <input
                id="device-wifi-ssid"
                value={ssid}
                onChange={(e) => {
                  setSsid(e.target.value)
                  setSaveError(null)
                }}
                disabled={busy}
                placeholder="选择上方 WiFi，或手动输入"
                autoComplete="off"
                spellCheck={false}
                className={inputCls}
              />
              <p className="mt-1 text-[11px] text-slate-400">中文 SSID 原样发送，按 UTF-8 最长 32 字节校验。</p>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-500" htmlFor="device-wifi-password">
                WiFi 密码
              </label>
              <div className="relative">
                <input
                  id="device-wifi-password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value)
                    setSaveError(null)
                  }}
                  disabled={busy}
                  placeholder="开放网络可留空"
                  autoComplete="new-password"
                  className={`${inputCls} pr-10`}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  disabled={busy}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1 text-slate-400 hover:bg-orange-50 hover:text-slate-600 disabled:cursor-not-allowed"
                  aria-label={showPassword ? '隐藏密码' : '显示密码'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              <p className="mt-1 text-[11px] text-slate-400">
                密码只转发给设备并写入设备 NVS，监测页不会保存或回显。
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-t border-orange-50 pt-4">
            <button
              type="button"
              onClick={onSave}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white shadow-sm shadow-orange-200 transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
              {saving ? '正在保存…' : '保存并连接'}
            </button>
            <span className="ml-auto self-center text-[11px] text-slate-400">
              <AlertTriangle className="mr-1 inline h-3 w-3" />
              保存后设备重启，正在进行的拍照/上传会中断
            </span>
          </div>
        </div>
      )}
    </section>
  )
}
