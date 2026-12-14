"""POST /api/chat —— AI 健康助手对话（流式 / 非流式）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.ai import chat as chat_agent
from app.core.database import get_db
from app.core.response import ApiResponse
from app.schemas.chat import ChatRequest

router = APIRouter()


@router.post("/chat")
async def chat(body: ChatRequest, db: Session = Depends(get_db)):
    history = [h.model_dump() for h in body.history] if body.history else []
    if body.stream:
        return StreamingResponse(
            chat_agent.chat_stream_events(
                db, body.question, body.device_id, history
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # 禁用反向代理缓冲，保证逐字推送
            },
        )
    result = await chat_agent.chat_reply(db, body.question, body.device_id, history)
    return ApiResponse.ok(result)
