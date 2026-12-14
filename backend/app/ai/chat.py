"""AI 健康助手对话 agent（RAG 检索增强 + 可选历史摘要 + VLM 生成，含降级）。

流程：
    用户问题 → RAG 检索 top-k 知识 →（可选）查设备近 7 天检测摘要
    → 拼人格化 prompt → VLM 纯文本生成回答
    → 未配密钥 / 调用失败 / 流中断 → 降级为基于知识库的规则回答

保证：任意路径失败都返回可用回答（HTTP 200），不抛异常中断主流程。
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import timedelta, timezone
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.ai import rag, vlm
from app.core.timezone import as_shanghai, now_shanghai
from app.models.analysis_record import AnalysisRecord
from app.models.health_profile import HealthProfile

# ---------- 人格化系统提示 ----------
SYSTEM_PROMPT = """你是「大便先生」—— 一位温柔、靠谱的猫咪健康助手，背后是专业的兽医常识。
回答要求：
1. 先共情（理解养猫人的担心），再给信息，语气像一个懂行的朋友，不要冷冰冰的说明书；
2. 严格基于下方给出的知识库内容回答，不编造疾病名称或诊疗方案；
3. 给出 1-2 条可执行的小建议（观察要点、家庭护理、何时该就医）；
4. 遇到严重信号（血便、持续呕吐、精神差、拒食、幼猫腹泻、尿闭等），明确建议尽快就医，不给确定性诊断；
5. 回答控制在 200 字以内，口语化中文。"""

# 无知识命中时的兜底文案
_NO_HIT_FALLBACK = (
    "这个问题我暂时没匹配到特别对口的健康知识。猫咪的健康无小事，"
    "如果它出现持续呕吐、精神萎靡、拒食、血便或尿不出来，请尽快联系兽医。"
    "你也可以补充一下症状、持续时间和精神食欲，我帮你再看看。"
)

_MAX_HISTORY = 20


# ---------- RAG 检索 ----------
def _full_entries(question: str, top_k: int = 3) -> List[Tuple[Dict[str, Any], float]]:
    return rag.retrieve(question, top_k=top_k)


def _sources_view(entries: List[Tuple[Dict[str, Any], float]]) -> List[Dict[str, Any]]:
    return [
        {"id": e.get("id"), "title": e.get("title"), "score": round(float(s), 4)}
        for e, s in entries
    ]


# ---------- 历史摘要 ----------
def build_history_summary(
    db: Session, device_id: Optional[str], days: int = 7, limit: int = 5
) -> Optional[str]:
    """查设备近 days 天已完成检测，拼成一段自然语言摘要；无记录返回 None。"""
    if not device_id:
        return None
    start_utc = (now_shanghai() - timedelta(days=days)).astimezone(timezone.utc)
    rows = (
        db.query(
            AnalysisRecord.captured_at,
            AnalysisRecord.health_score,
            AnalysisRecord.color,
            AnalysisRecord.shape,
            AnalysisRecord.has_blood,
            AnalysisRecord.has_mucus,
        )
        .filter(
            AnalysisRecord.device_id == device_id,
            AnalysisRecord.status == "completed",
            AnalysisRecord.captured_at >= start_utc,
        )
        .order_by(desc(AnalysisRecord.captured_at))
        .limit(limit)
        .all()
    )
    if not rows:
        return None
    parts = [f"近 {days} 天检测记录（最近 {len(rows)} 条）："]
    for r in rows:
        d = as_shanghai(r.captured_at).strftime("%m-%d")
        score = f"{int(r.health_score)}分" if r.health_score is not None else "未评分"
        color = r.color or "未知"
        shape = r.shape or "未知"
        flags = []
        if r.has_blood:
            flags.append("带血")
        if r.has_mucus:
            flags.append("带粘液")
        flag_str = ("、" + "、".join(flags)) if flags else ""
        parts.append(f"- {d}：健康{score}，颜色{color}，性状{shape}{flag_str}")
    return "\n".join(parts)


# ---------- 猫咪档案摘要 ----------
def build_cat_profile(db: Session, device_id: Optional[str]) -> Optional[str]:
    """查该设备的猫咪档案，拼成自然语言摘要；无档案返回 None。缺失字段跳过。"""
    if not device_id:
        return None
    row = (
        db.query(HealthProfile)
        .filter(HealthProfile.device_id == device_id)
        .order_by(desc(HealthProfile.created_at))
        .first()
    )
    if not row:
        return None

    # 身份段：名字 + 年龄 + 性别 + 品种
    identity_bits: List[str] = []
    if row.cat_name:
        identity_bits.append(row.cat_name)
    if row.age_months is not None:
        years, months = divmod(int(row.age_months), 12)
        if years and months:
            identity_bits.append(f"{years}岁{months}个月")
        elif years:
            identity_bits.append(f"{years}岁")
        else:
            identity_bits.append(f"{months}个月")
    if row.gender == "male":
        identity_bits.append("公猫")
    elif row.gender == "female":
        identity_bits.append("母猫")
    elif row.gender == "unknown":
        identity_bits.append("性别未知")
    if row.breed:
        identity_bits.append(row.breed)

    segments: List[str] = []
    segments.append("猫咪档案：" + ("，".join(identity_bits) if identity_bits else "这只猫"))

    # 基线段
    baseline_bits: List[str] = []
    if row.baseline_color:
        baseline_bits.append(row.baseline_color)
    if row.baseline_shape:
        baseline_bits.append(row.baseline_shape)
    if baseline_bits:
        segments.append("基线" + "".join(baseline_bits) + "便")
    if row.baseline_weight_g is not None:
        segments.append(f"基线单次排便约{int(row.baseline_weight_g)}克")

    if row.notes:
        segments.append(f"备注：{row.notes}")

    return "；".join(segments) + "。"


# ---------- 构造 messages ----------
def _build_messages(
    question: str,
    history: List[Dict[str, str]],
    entries: List[Tuple[Dict[str, Any], float]],
    history_summary: Optional[str],
    cat_profile: Optional[str] = None,
) -> List[Dict[str, str]]:
    ctx: List[str] = []
    if entries:
        ctx.append(
            "【知识库参考】\n"
            + "\n".join(f"- {e.get('title')}：{e.get('content')}" for e, _ in entries)
        )
    else:
        ctx.append("【知识库参考】暂无匹配条目，若问题超出常识范围请建议就医。")
    # 顺序：通用知识 → 猫咪静态档案 → 近期动态检测，由泛到专
    if cat_profile:
        ctx.append("【猫咪档案】\n" + cat_profile)
    if history_summary:
        ctx.append("【猫咪近期检测摘要】\n" + history_summary)
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT + "\n\n" + "\n\n".join(ctx)}
    ]
    for h in history[-_MAX_HISTORY:]:
        if h.get("role") in ("user", "assistant") and h.get("content"):
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": question})
    return messages


# ---------- 降级回答（规则，温暖版）----------
def compose_degraded_reply(
    question: str,
    entries: List[Tuple[Dict[str, Any], float]],
    history_summary: Optional[str],
    cat_profile: Optional[str] = None,
) -> str:
    # 只有知识条目、猫咪档案、检测摘要三者全空时才走纯兜底；
    # 只要档案或检测摘要任一存在，就必须带上，不能因没命中知识而早退丢失。
    if not entries and not cat_profile and not history_summary:
        return _NO_HIT_FALLBACK

    lines: List[str] = []
    if entries:
        lines.append("先别太担心，我查了一下相关的健康知识：")
        for e, _ in entries:
            lines.append(f"· {e.get('title')}：{e.get('content')}")
    else:
        # 没命中知识库，但手上有猫咪档案/检测数据 → 换个不误导的暖场
        lines.append("关于你家猫咪，我整理了一下目前掌握的情况：")
    if cat_profile:
        lines.append("")
        lines.append("这只猫咪的档案是：")
        lines.append(cat_profile)
    if history_summary:
        lines.append("")
        lines.append("结合你家猫咪最近的检测情况：")
        lines.append(history_summary)
    lines.append("")
    lines.append("小建议：先观察 12-24 小时，留意精神、食欲和饮水；如果异常持续或加重，及时就医最稳妥。")
    return "\n".join(lines)


# ---------- LLM 调用（async，不阻塞事件循环）----------
_client: Any = None  # AsyncOpenAI 单例


def _get_client():
    global _client
    cfg = vlm.get_vlm_config()
    if not cfg["api_key"]:
        return None
    if _client is None:
        from openai import AsyncOpenAI

        _client = AsyncOpenAI(
            api_key=cfg["api_key"],
            base_url=cfg["base_url"] or None,
            timeout=cfg["timeout"],
        )
    return _client


def _model_name() -> str:
    return vlm.get_vlm_config()["model"]


async def llm_reply(messages: List[Dict[str, str]]) -> Tuple[Optional[str], Dict[str, Any]]:
    """非流式生成。返回 (reply, meta)；失败 reply=None。"""
    client = _get_client()
    if not client:
        return None, {"used": False, "reason": "no_api_key", "model": _model_name()}
    try:
        resp = await client.chat.completions.create(
            model=_model_name(),
            messages=messages,
            temperature=0.7,
            max_tokens=1000,
        )
        text = resp.choices[0].message.content or ""
        return text, {"used": True, "model": _model_name()}
    except Exception as e:  # noqa: BLE001 — 降级链兜底
        return None, {
            "used": False,
            "reason": f"llm_error: {type(e).__name__}: {str(e)[:200]}",
            "model": _model_name(),
        }


async def llm_stream(messages: List[Dict[str, str]]) -> AsyncGenerator[str, None]:
    """流式生成，yield 增量文本片段；无 key 或创建失败时抛异常，由调用方降级。"""
    client = _get_client()
    if not client:
        raise RuntimeError("no_api_key")
    stream = await client.chat.completions.create(
        model=_model_name(),
        messages=messages,
        temperature=0.7,
        max_tokens=1000,
        stream=True,
    )
    async for chunk in stream:
        try:
            delta = chunk.choices[0].delta.content
        except Exception:  # noqa: BLE001
            delta = None
        if delta:
            yield delta


# ---------- 降级打字机：把文本切片 + 微小延时，保证流式 UX 一致 ----------
async def _char_stream(text: str, chunk_size: int = 2) -> AsyncGenerator[str, None]:
    for i in range(0, len(text), chunk_size):
        yield text[i : i + chunk_size]
        await asyncio.sleep(0.01)


def _sse(event: Dict[str, Any]) -> str:
    return "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"


# ---------- 对外：非流式 ----------
async def chat_reply(
    db: Session,
    question: str,
    device_id: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    t0 = time.time()
    entries = _full_entries(question, top_k=3)
    sources = _sources_view(entries)
    history_summary = build_history_summary(db, device_id)
    cat_profile = build_cat_profile(db, device_id)
    messages = _build_messages(
        question, history or [], entries, history_summary, cat_profile
    )

    reply, meta = await llm_reply(messages)
    if reply is None:
        reply = compose_degraded_reply(
            question, entries, history_summary, cat_profile
        )
        mode = "degraded"
        reason = meta.get("reason")
    else:
        mode = "llm"
        reason = None

    return {
        "reply": reply,
        "sources": sources,
        "mode": mode,
        "reason": reason,
        "latency_ms": int((time.time() - t0) * 1000),
    }


# ---------- 对外：流式事件生成器 ----------
async def chat_stream_events(
    db: Session,
    question: str,
    device_id: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
) -> AsyncGenerator[str, None]:
    t0 = time.time()
    entries = _full_entries(question, top_k=3)
    sources = _sources_view(entries)
    history_summary = build_history_summary(db, device_id)
    cat_profile = build_cat_profile(db, device_id)
    messages = _build_messages(
        question, history or [], entries, history_summary, cat_profile
    )

    async def _emit_degraded(reason: str) -> AsyncGenerator[str, None]:
        reply = compose_degraded_reply(
            question, entries, history_summary, cat_profile
        )
        yield _sse({"type": "start", "sources": sources, "mode": "degraded", "reason": reason})
        async for chunk in _char_stream(reply):
            yield _sse({"type": "delta", "text": chunk})
        yield _sse(
            {
                "type": "done",
                "reply": reply,
                "mode": "degraded",
                "reason": reason,
                "latency_ms": int((time.time() - t0) * 1000),
            }
        )

    # 无密钥 → 直接降级（不进入 LLM 流）
    if not vlm.get_vlm_config()["api_key"]:
        async for ev in _emit_degraded("no_api_key"):
            yield ev
        return

    full: List[str] = []
    started = False
    try:
        async for delta in llm_stream(messages):
            if not started:
                yield _sse({"type": "start", "sources": sources, "mode": "llm", "reason": None})
                started = True
            full.append(delta)
            yield _sse({"type": "delta", "text": delta})
        if not started:
            # 模型返回为空 → 降级（此时尚未发出任何事件）
            async for ev in _emit_degraded("llm_empty"):
                yield ev
            return
        yield _sse(
            {
                "type": "done",
                "reply": "".join(full),
                "mode": "llm",
                "reason": None,
                "latency_ms": int((time.time() - t0) * 1000),
            }
        )
    except Exception as e:  # noqa: BLE001 — 流中断降级
        reason = f"llm_error: {type(e).__name__}: {str(e)[:200]}"
        if not started:
            async for ev in _emit_degraded(reason):
                yield ev
        else:
            # 已吐出部分内容 → error + done(partial)，前端用 done.reply 兜底
            yield _sse({"type": "error", "reason": reason})
            yield _sse(
                {
                    "type": "done",
                    "reply": "".join(full),
                    "mode": "degraded",
                    "reason": reason,
                    "latency_ms": int((time.time() - t0) * 1000),
                }
            )
