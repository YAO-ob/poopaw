"""
AI 分析模块入口。

【冻结契约】
    对外唯一入口：async def analyze(image_path: str) -> AnalysisResult
    返回字段一旦确定不得删除/重命名；如需扩展请新增字段（向后兼容）。

【实现】
    真实管线位于 app.ai.pipeline：
        YOLO 检测 → OpenCV 特征 → (VLM 直判 + RAG) → 规则交叉验证 → 结果
    analyze() 仅负责把重 CPU / 重 IO 的推理放到线程池，不阻塞事件循环。
    读图失败 / 解码失败时 pipeline 抛异常，由上层 service 捕获并置为 failed。
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from app.ai import pipeline


@dataclass
class AnalysisResult:
    """AI 分析的结构化输出（落库字段的来源）。"""
    health_score: int
    has_blood: bool
    has_mucus: bool
    color: str
    shape: str
    advice: str
    raw_features: Dict[str, Any] = field(default_factory=dict)
    foreign_objects: Optional[Dict[str, Any]] = None
    # frequency 不在此计算：由 service 结合近 24h 历史记录统计
    frequency: Optional[float] = None


async def analyze(image_path: str) -> AnalysisResult:
    """分析单张猫砂盆图片。

    重 CPU（YOLO / OpenCV）与重 IO（VLM 接口）均在 `asyncio.to_thread`
    线程池中执行，避免阻塞 FastAPI 事件循环。
    失败时抛出异常，由上层 service 捕获并将记录置为 failed。
    """
    result = await asyncio.to_thread(pipeline.run, image_path)
    return AnalysisResult(**result)
