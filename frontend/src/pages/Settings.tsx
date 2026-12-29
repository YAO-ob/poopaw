import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Settings as SettingsIcon,
  CheckCircle2,
  AlertTriangle,
  Eye,
  EyeOff,
  Zap,
  Save,
  Trash2,
  ChevronDown,
  Loader2,
} from 'lucide-react'
import { getVlmSettings, saveVlmSettings, testVlmSettings } from '../api/endpoints'
import type { VlmSettings, VlmSettingsUpdate, VlmTestResult } from '../api/types'
import { ApiError } from '../api/client'
import { toast } from '../components/Toast'
import { Loading, ErrorBox } from '../components/State'
import DeviceWifiCard from '../components/DeviceWifiCard'

/** 服务商预设：点选即回填 base_url + model */
const PROVIDERS: { label: string; url: string; model: string }[] = [
  { label: 'OpenAI', url: 'https://api.openai.com/v1', model: 'gpt-4o' },
  { label: 'DeepSeek', url: 'https://api.deepseek.com/v1', model: 'deepseek-flash' },
  { label: '通义千问', url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-vl-plus' },
  { label: '智谱', url: 'https://open.bigmodel.cn/api/paas/v4', model: 'glm-4v' },
  { label: 'Kimi', url: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k' },
]

/** 默认选中 DeepSeek */
const DEFAULT_PROVIDER = PROVIDERS[1]

const SOURCE_LABEL: Record<VlmSettings['source'], string> = {
  runtime: '运行时配置',
  env: '环境变量',
  none: '未配置',
}

/** 根据 api_base 反查服务商（匹配不上返回 null） */
function matchProvider(base: string): string | null {
  const b = (base || '').trim()
  const found = PROVIDERS.find((p) => p.url === b)
  return found ? found.label : null
}

export default function Settings() {
  const [settings, setSettings] = useState<VlmSettings | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // 表单仅在本次内存中持有，绝不写入 localStorage / sessionStorage
  const [apiBase, setApiBase] = useState(DEFAULT_PROVIDER.url)
  const [apiKey, setApiKey] = useState('')
  const [model, setModel] = useState(DEFAULT_PROVIDER.model)
  const [selectedProvider, setSelectedProvider] = useState<string | null>(DEFAULT_PROVIDER.label)
  const [showKey, setShowKey] = useState(false)
  const [advancedOpen, setAdvancedOpen] = useState(false)

  const [testing, setTesting] = useState(false)
  const [saving, setSaving] = useState(false)
  const [clearing, setClearing] = useState(false)
  const [testResult, setTestResult] = useState<VlmTestResult | null>(null)

  const busy = testing || saving || clearing

  const loadSettings = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const s = await getVlmSettings()
      setSettings(s)
      // 回填 api_base / model；api_key 后端不返回明文，绝不回填
      const base = s.api_base || DEFAULT_PROVIDER.url
      const mdl = s.model || DEFAULT_PROVIDER.model
      setApiBase(base)
      setModel(mdl)
      setSelectedProvider(matchProvider(base))
      setApiKey('')
      setTestResult(null)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : '加载配置失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadSettings()
  }, [loadSettings])

  /** 构造保存/测试请求体：只传非空字段；api_key 留空 = 不改动（安全保留） */
  const buildBody = (): VlmSettingsUpdate => {
    const body: VlmSettingsUpdate = {}
    const base = apiBase.trim()
    const key = apiKey
    const mdl = model.trim()
    if (base) body.api_base = base
    if (key) body.api_key = key
    if (mdl) body.model = mdl
    return body
  }

  const selectProvider = (p: (typeof PROVIDERS)[number]) => {
    setApiBase(p.url)
    setModel(p.model)
    setSelectedProvider(p.label)
  }

  const onTest = async () => {
    setTesting(true)
    setTestResult(null)
    try {
      const res = await testVlmSettings(buildBody())
      setTestResult(res)
      if (res.ok) {
        toast.success(`连接成功，模型 ${res.model}`)
      } else {
        toast.error(res.error || '连接失败')
      }
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : '测试失败'
      setTestResult({ ok: false, model: model || '-', latency_ms: 0, error: msg })
      toast.error(msg)
    } finally {
      setTesting(false)
    }
  }

  const onSave = async () => {
    setSaving(true)
    try {
      const s = await saveVlmSettings(buildBody())
      setSettings(s)
      // 回填最新 base/model 并重新匹配服务商高亮；清空 key 输入框（状态由 settings 体现）
      setApiBase(s.api_base || DEFAULT_PROVIDER.url)
      setModel(s.model || DEFAULT_PROVIDER.model)
      setSelectedProvider(matchProvider(s.api_base || ''))
      setApiKey('')
      setShowKey(false)
      setTestResult(null)
      toast.success('已保存，立即生效')
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  /** 清除已配置的 Key：明确传空字符串触发后端清除（不走 buildBody 的"留空不改动"） */
  const onClear = async () => {
    setClearing(true)
    try {
      await saveVlmSettings({ api_key: '' })
      setApiKey('')
      setShowKey(false)
      setTestResult(null)
      await loadSettings()
      toast.success('已清除 API Key')
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : '清除失败')
    } finally {
      setClearing(false)
    }
  }

  const inputCls =
    'w-full rounded-xl border border-orange-200 bg-white px-3 py-2 text-sm text-slate-700 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100'

  const chipBtn = (active: boolean) =>
    `rounded-full border px-3 py-1.5 text-xs font-medium transition ${
      active
        ? 'border-brand-300 bg-brand-50 text-brand-700'
        : 'border-orange-200 bg-white text-slate-500 hover:bg-orange-50'
    }`

  const currentProviderLabel = useMemo(() => selectedProvider ?? '自定义', [selectedProvider])

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-800">系统设置</h1>
        <p className="mt-1 text-sm text-slate-500">设备 WiFi 配置与 AI 大模型配置，保存后立即生效。</p>
      </div>

      {/* 设备 WiFi：设备在线时由后端经局域网下发；离线时走 Poopaw-Setup 热点兜底 */}
      <DeviceWifiCard />

      <div>
        <h2 className="text-lg font-semibold text-slate-800">AI 大模型（VLM）配置</h2>
        <p className="mt-1 text-sm text-slate-500">
          选择服务商并填入 API Key 即可（/api/settings/vlm，字段对齐 API.md 第 10 节），保存后立即生效。
        </p>
      </div>

      {/* 醒目状态条 */}
      {settings && (
        <div
          className={`flex items-center gap-2.5 rounded-2xl border px-4 py-3 text-sm shadow-sm ${
            settings.configured
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
              : 'border-amber-200 bg-amber-50 text-amber-800'
          }`}
        >
          {settings.configured ? (
            <>
              <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
              <span>
                <span className="font-semibold">● 大模型已启用</span>
                （来源：{SOURCE_LABEL[settings.source]}）
                {settings.model && <> · 当前模型 <span className="font-mono font-medium">{settings.model}</span></>}
                {settings.api_key_masked && (
                  <> · Key <span className="font-mono">{settings.api_key_masked}</span></>
                )}
              </span>
            </>
          ) : (
            <>
              <AlertTriangle className="h-5 w-5 shrink-0 text-amber-600" />
              <span>
                <span className="font-semibold">⚠ 当前未配置 API Key</span>
                ，AI 分析与聊天将走降级规则，大模型未启用。
              </span>
            </>
          )}
        </div>
      )}

      {loading ? (
        <Loading label="加载配置…" />
      ) : error ? (
        <ErrorBox message={error} onRetry={loadSettings} />
      ) : (
        <div className="rounded-2xl border border-orange-100 bg-white p-5 shadow-sm shadow-orange-100/40">
          <div className="space-y-5">
            {/* 服务商选择 */}
            <div>
              <label className="mb-1.5 block text-sm font-medium text-slate-700">服务商</label>
              <div className="flex flex-wrap gap-1.5">
                {PROVIDERS.map((p) => (
                  <button
                    key={p.label}
                    type="button"
                    onClick={() => selectProvider(p)}
                    disabled={busy}
                    className={chipBtn(selectedProvider === p.label)}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
              <p className="mt-1.5 text-[11px] text-slate-400">
                当前：<span className="font-medium text-slate-500">{currentProviderLabel}</span>
                {selectedProvider && <> · 模型 <span className="font-mono">{model}</span></>}
              </p>
            </div>

            {/* API Key */}
            <div>
              <label className="mb-1.5 block text-sm font-medium text-slate-700">API Key</label>
              <div className="relative">
                <input
                  type={showKey ? 'text' : 'password'}
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  placeholder={settings?.configured ? '已配置，更换请输入新 key' : '填入 API Key'}
                  autoComplete="off"
                  className={`${inputCls} pr-10`}
                />
                <button
                  type="button"
                  onClick={() => setShowKey((v) => !v)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1 text-slate-400 hover:bg-orange-50 hover:text-slate-600"
                  aria-label={showKey ? '隐藏' : '显示'}
                  tabIndex={-1}
                >
                  {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              <p className="mt-1.5 text-[11px] text-slate-400">
                密钥仅保存在后端运行时配置中，前端不会存储或回显明文。
              </p>
            </div>

            {/* 高级选项：Base URL / 模型名微调 */}
            <div className="rounded-xl border border-orange-100 bg-orange-50/30">
              <button
                type="button"
                onClick={() => setAdvancedOpen((v) => !v)}
                className="flex w-full items-center justify-between px-3 py-2 text-left text-xs font-medium text-slate-500 hover:text-slate-700"
              >
                <span>高级选项（Base URL / 模型名）</span>
                <ChevronDown
                  className={`h-4 w-4 transition-transform ${advancedOpen ? 'rotate-180' : ''}`}
                />
              </button>
              {advancedOpen && (
                <div className="space-y-3 border-t border-orange-100 px-3 py-3">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-500">API Base URL</label>
                    <input
                      value={apiBase}
                      onChange={(e) => {
                        setApiBase(e.target.value)
                        setSelectedProvider(matchProvider(e.target.value))
                      }}
                      placeholder={DEFAULT_PROVIDER.url}
                      className={inputCls}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-medium text-slate-500">模型名</label>
                    <input
                      value={model}
                      onChange={(e) => setModel(e.target.value)}
                      placeholder={DEFAULT_PROVIDER.model}
                      className={inputCls}
                    />
                  </div>
                  <p className="text-[11px] text-slate-400">
                    通常无需修改；切换服务商会自动覆盖此处的值。
                  </p>
                </div>
              )}
            </div>

            {/* 测试结果 */}
            {testResult && (
              <div
                className={`rounded-xl border px-4 py-3 text-sm ${
                  testResult.ok
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                    : 'border-red-200 bg-red-50 text-red-700'
                }`}
              >
                {testResult.ok ? (
                  <span>
                    <span className="font-semibold">连接成功</span>，模型{' '}
                    <span className="font-mono">{testResult.model}</span>，耗时 {testResult.latency_ms} ms
                  </span>
                ) : (
                  <span>
                    <span className="font-semibold">连接失败：</span>
                    {testResult.error || '未知错误'}
                  </span>
                )}
              </div>
            )}

            {/* 操作按钮 */}
            <div className="flex flex-wrap gap-2 border-t border-orange-50 pt-4">
              <button
                onClick={onTest}
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-xl border border-orange-200 bg-white px-4 py-2 text-sm font-medium text-slate-600 transition hover:bg-orange-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {testing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Zap className="h-4 w-4 text-amber-500" />}
                测试连接
              </button>
              <button
                onClick={onSave}
                disabled={busy}
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white shadow-sm shadow-orange-200 transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
                保存
              </button>
              {settings?.configured && (
                <button
                  onClick={onClear}
                  disabled={busy}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-red-200 bg-white px-4 py-2 text-sm font-medium text-red-600 transition hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {clearing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />}
                  清除 Key
                </button>
              )}
              <span className="ml-auto self-center text-[11px] text-slate-400">
                <SettingsIcon className="mr-1 inline h-3 w-3" />
                配置保存后立即生效，无需重启后端
              </span>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
