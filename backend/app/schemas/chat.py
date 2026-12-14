"""AI 健康助手对话相关 schema。"""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class ChatHistoryItem(BaseModel):
    role: str  # "user" | "assistant"
    content: str

    @field_validator("role")
    @classmethod
    def _check_role(cls, v: str) -> str:
        if v not in ("user", "assistant"):
            raise ValueError("role must be 'user' or 'assistant'")
        return v


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000, description="用户问题")
    device_id: Optional[str] = Field(None, description="关联设备编号，传入则带近期检测摘要")
    stream: bool = Field(False, description="是否流式 SSE 返回")
    history: List[ChatHistoryItem] = Field(default_factory=list, description="多轮上下文，最多 20 条")

    @field_validator("history")
    @classmethod
    def _cap_history(cls, v: List[ChatHistoryItem]) -> List[ChatHistoryItem]:
        return v[:20]

    @field_validator("device_id")
    @classmethod
    def _strip_device(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None
