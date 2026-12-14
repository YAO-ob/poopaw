import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Send, Sparkles, StopCircle, User, Mic } from 'lucide-react'
import { streamChat } from '../api/endpoints'
import type { ChatMode, ChatSource } from '../api/types'
import { toast } from '../components/Toast'
import PoopAvatar from '../components/PoopAvatar'
import { useCat } from '../store/CatContext'

/** Web Speech API 最小类型声明（Chrome/Edge 支持；Firefox/Safari 下为 undefined，前端优雅降级） */
type SRResult = { 0: { transcript: string }; isFinal: boolean }
type SREvent = { resultIndex: number; results: { length: number; [i: number]: SRResult } }
type SpeechRecognitionLike = {
  lang: string
  interimResults: boolean
  continuous: boolean
  start: () => void
  stop: () => void
  abort: () => void
  onresult: ((e: SREvent) => void) | null
  onend: (() => void) | null
  onerror: ((e: { error: string }) => void) | null
}
declare global {
  interface Window {
    SpeechRecognition?: new () => SpeechRecognitionLike
    webkitSpeechRecognition?: new () => SpeechRecognitionLike
  }
}
const SpeechRecognitionCtor: (new () => SpeechRecognitionLike) | undefined =
  typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : undefined

interface UiMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  sources?: ChatSource[]
  mode?: ChatMode
  streaming?: boolean
  failed?: boolean
}

/** 空状态的快捷提问（演示友好） */
const SUGGESTIONS = [
  '我家猫今天软便，要紧吗？',
  '便便里带血是什么情况？',
  '幼猫一直腹泻该怎么办？',
  '猫咪最近食欲不好怎么办？',
]

const uid = () => `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`

function Dot({ delay }: { delay: string }) {
  return (
    <span
      className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400"
      style={{ animationDelay: delay }}
    />
  )
}

export default function AIChat() {
  const [params] = useSearchParams()
  const [messages, setMessages] = useState<UiMessage[]>([])
  const [input, setInput] = useState('')
  const { currentCat } = useCat()
  // 支持从其他页面带 ?device_id=xxx 跳转进来；无 URL 参数时默认跟随当前猫
  const urlDevice = params.get('device_id')
  const [deviceId, setDeviceId] = useState(urlDevice ?? currentCat?.device_id ?? '')
  useEffect(() => {
    setDeviceId(urlDevice ?? currentCat?.device_id ?? '')
  }, [urlDevice, currentCat?.device_id])
  const [sending, setSending] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)

  // 新消息到达自动滚到底
  useEffect(() => {
    const el = scrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages])

  const updateAsst = (id: string, patch: Partial<UiMessage>) => {
    setMessages((prev) => prev.map((m) => (m.id === id ? { ...m, ...patch } : m)))
  }

  const send = async (question?: string) => {
    const text = (question ?? input).trim()
    if (!text || sending) return

    // 多轮：取最近 20 条已完成的消息作为 history 传给后端
    const history = messages
      .filter((m) => !m.streaming && !m.failed && m.content)
      .slice(-20)
      .map((m) => ({ role: m.role, content: m.content }))

    const asstId = uid()
    setMessages((prev) => [
      ...prev,
      { id: uid(), role: 'user', content: text },
      // 先插入一条空的助手消息，展示「思考中」加载态
      { id: asstId, role: 'assistant', content: '', streaming: true },
    ])
    setInput('')
    setSending(true)

    const controller = new AbortController()
    abortRef.current = controller

    await streamChat(
      {
        question: text,
        device_id: deviceId.trim() || undefined,
        history,
      },
      {
        // start：拿到引用来源 + 本次模式（llm / degraded）
        onStart: (sources, mode) => updateAsst(asstId, { sources, mode }),
        // delta：逐字追加
        onDelta: (t) =>
          setMessages((prev) =>
            prev.map((m) => (m.id === asstId ? { ...m, content: m.content + t } : m)),
          ),
        // done：用完整 reply 兜底
        onDone: (reply, mode) => {
          updateAsst(asstId, { content: reply, mode, streaming: false })
          setSending(false)
        },
        // 流内 error：随后仍会跟 done，无需中断
        onError: () => {},
        // 仅网络层错误才提示（降级不是错误）
        onNetworkError: (msg) => {
          updateAsst(asstId, { streaming: false, failed: true })
          setSending(false)
          toast.error(`AI 服务暂时不可用：${msg}`)
        },
      },
      controller.signal,
    )
  }

  const stop = () => {
    abortRef.current?.abort()
    setMessages((prev) => prev.map((m) => (m.streaming ? { ...m, streaming: false } : m)))
    setSending(false)
  }

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send()
    }
  }

  // ---- 语音输入（Web Speech API）：不支持的浏览器隐藏按钮，绝不影响文字输入 ----
  const [voiceSupported] = useState<boolean>(!!SpeechRecognitionCtor)
  const [listening, setListening] = useState(false)
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)
  const finalTextRef = useRef<string>('')
  // 用 ref 持有最新 send，语音回调里只调 ref，规避闭包旧值与 TDZ 风险
  const sendRef = useRef<(q?: string) => void>(() => {})
  useEffect(() => {
    sendRef.current = send
  }, [send])
  // 卸载时中止识别、释放麦克风
  useEffect(() => {
    return () => {
      recognitionRef.current?.abort()
      recognitionRef.current = null
    }
  }, [])

  const startVoice = () => {
    if (!SpeechRecognitionCtor || sending) return
    const rec = new SpeechRecognitionCtor()
    rec.lang = 'zh-CN'
    rec.interimResults = true
    rec.continuous = false
    finalTextRef.current = ''
    rec.onresult = (e: SREvent) => {
      let interim = ''
      let finalText = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i]
        if (r.isFinal) finalText += r[0].transcript
        else interim += r[0].transcript
      }
      if (finalText) finalTextRef.current += finalText
      // 实时把转写（已确认 + 临时）写进输入框，让用户看到结果
      setInput((finalTextRef.current + interim).trim())
    }
    rec.onend = () => {
      setListening(false)
      recognitionRef.current = null
      const text = finalTextRef.current.trim()
      if (text) {
        // 识别结束自动发送，完全复用现有 send（多轮 history / device_id 全部生效）
        sendRef.current(text)
      }
    }
    rec.onerror = (e: { error: string }) => {
      setListening(false)
      recognitionRef.current = null
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        toast.error('麦克风权限被拒绝，请在浏览器设置里允许后重试')
      } else if (e.error === 'no-speech') {
        toast.info('没有听到声音，请再试一次')
      }
    }
    recognitionRef.current = rec
    setListening(true)
    rec.start()
  }

  const toggleVoice = () => {
    if (listening) recognitionRef.current?.stop()
    else startVoice()
  }

  return (
    <div className="flex h-[calc(100vh-8.5rem)] flex-col md:h-[calc(100vh-4rem)]">
      {/* 头部 */}
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-bold text-slate-800">
            <Sparkles className="h-5 w-5 text-brand-500" /> AI 助手
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            基于健康知识库回答，填写设备编号可结合近 7 天检测记录
          </p>
        </div>
        <input
          value={deviceId}
          onChange={(e) => setDeviceId(e.target.value)}
          placeholder="设备编号（可选）如 LITTER-001"
          className="w-60 rounded-xl border border-orange-200 bg-white px-3 py-2 text-sm text-slate-700 placeholder:text-slate-400 focus:border-brand-400 focus:outline-none focus:ring-2 focus:ring-brand-100"
        />
      </div>

      {/* 消息区 */}
      <div ref={scrollRef} className="min-h-0 flex-1 space-y-4 overflow-y-auto pr-1">
        {messages.length === 0 && (
          <div className="rounded-2xl border border-orange-100 bg-white/60 p-8 text-center shadow-sm shadow-orange-100/40">
            <PoopAvatar className="mx-auto h-14 w-14 drop-shadow-sm" />
            <p className="mt-3 text-base font-semibold text-slate-700">你好，我是粑粑博士 🎓</p>
            <p className="mt-1 text-sm text-slate-500">关于猫咪便便和健康的问题，都可以问我</p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  className="rounded-full border border-orange-200 bg-white px-3 py-1.5 text-xs text-slate-600 transition hover:border-brand-300 hover:bg-brand-50 hover:text-brand-700"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => (
          <div
            key={m.id}
            className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            <div className={`flex max-w-[85%] gap-2 ${m.role === 'user' ? 'flex-row-reverse' : ''}`}>
              <div
                className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${
                  m.role === 'user' ? 'bg-brand-100 text-brand-600' : 'border border-orange-200 bg-white'
                }`}
              >
                {m.role === 'user' ? <User className="h-4 w-4" /> : <PoopAvatar className="h-5 w-5" />}
              </div>
              <div
                className={`rounded-2xl px-4 py-2.5 text-sm leading-relaxed shadow-sm ${
                  m.role === 'user'
                    ? 'rounded-br-md bg-brand-500 text-white'
                    : 'rounded-bl-md border border-orange-100 bg-white text-slate-700'
                }`}
              >
                {m.streaming && !m.content ? (
                  <span className="inline-flex items-center gap-1 text-slate-400">
                    思考中
                    <span className="inline-flex gap-0.5">
                      <Dot delay="0ms" />
                      <Dot delay="150ms" />
                      <Dot delay="300ms" />
                    </span>
                  </span>
                ) : (
                  <div className="whitespace-pre-wrap">
                    {m.content || (m.failed ? '（本次回答未完成）' : '')}
                  </div>
                )}
                {m.streaming && !!m.content && (
                  <span className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-brand-400 align-middle" />
                )}

                {/* 引用来源 */}
                {m.sources && m.sources.length > 0 && (
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-orange-100/70 pt-2">
                    <span className="text-[11px] text-slate-400">参考：</span>
                    {m.sources.map((s) => (
                      <span
                        key={s.id}
                        className="rounded-full bg-orange-50 px-2 py-0.5 text-[11px] text-orange-700"
                      >
                        {s.title}
                      </span>
                    ))}
                  </div>
                )}

                {/* 降级提示：mode=degraded 不是错误，温柔说明即可，不弹报错 */}
                {m.mode === 'degraded' && !m.failed && (
                  <div className="mt-2 text-[11px] text-amber-600">
                    当前为知识库回答（未配置大模型密钥），内容仅供参考
                  </div>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* 输入区 */}
      <div className="mt-3 rounded-2xl border border-orange-100 bg-white p-2 shadow-sm shadow-orange-100/40">
        <div className="flex items-end gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            readOnly={listening}
            placeholder={
              listening ? '正在聆听…说点什么吧' : '问点什么…（Enter 发送，Shift+Enter 换行）'
            }
            className="max-h-32 min-h-[2.5rem] flex-1 resize-none bg-transparent px-2 py-2 text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none read-only:opacity-70"
          />
          {voiceSupported && (
            <button
              type="button"
              onClick={toggleVoice}
              title={listening ? '停止语音输入' : '语音输入（说完自动发送）'}
              disabled={sending}
              className={`relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition disabled:cursor-not-allowed disabled:opacity-50 ${
                listening ? 'bg-red-500 text-white' : 'bg-orange-50 text-brand-600 hover:bg-orange-100'
              }`}
            >
              {listening && (
                <span className="absolute inline-flex h-full w-full animate-ping rounded-xl bg-red-400 opacity-60" />
              )}
              <Mic className="relative h-4 w-4" />
            </button>
          )}
          {sending ? (
            <button
              onClick={stop}
              className="flex items-center gap-1 rounded-xl border border-red-200 bg-white px-3 py-2 text-sm font-medium text-red-600 transition hover:bg-red-50"
            >
              <StopCircle className="h-4 w-4" /> 停止
            </button>
          ) : (
            <button
              onClick={() => send()}
              disabled={!input.trim()}
              className="flex items-center gap-1 rounded-xl bg-brand-500 px-4 py-2 text-sm font-medium text-white transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Send className="h-4 w-4" /> 发送
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
