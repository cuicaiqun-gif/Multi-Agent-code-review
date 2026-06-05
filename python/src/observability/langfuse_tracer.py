"""
Langfuse 链路追踪 — 记录 Agent 执行链路、Token 消耗、节点延迟。
"""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager

from ..config import settings

logger = logging.getLogger(__name__)

_langfuse_client = None


def _get_langfuse():
    global _langfuse_client
    if _langfuse_client is None and settings.LANGFUSE_ENABLED:
        try:
            from langfuse import Langfuse
            _langfuse_client = Langfuse(
                public_key=settings.LANGFUSE_PUBLIC_KEY,
                secret_key=settings.LANGFUSE_SECRET_KEY,
                host=settings.LANGFUSE_HOST,
            )
        except Exception as e:
            logger.warning("Langfuse 初始化失败: %s", e)
    return _langfuse_client


@contextmanager
def trace_review(review_id: str, code_length: int = 0, language: str = ""):
    """追踪一次完整的代码审查流水线。"""
    lf = _get_langfuse()
    if not lf:
        yield None
        return

    start = time.time()
    trace = lf.trace(
        id=review_id,
        name="code_review_pipeline",
        metadata={"code_length": code_length, "language": language},
    )
    try:
        yield trace
        trace.update(
            output={"status": "completed"},
            metadata={"duration_sec": round(time.time() - start, 3)},
        )
    except Exception as e:
        trace.update(
            output={"status": "failed", "error": str(e)},
            metadata={"duration_sec": round(time.time() - start, 3)},
        )
        raise


@contextmanager
def trace_agent(trace, agent_name: str, input_data: dict | None = None):
    """追踪单个 Agent 节点的执行。"""
    lf = _get_langfuse()
    if not lf or not trace:
        yield None
        return

    start = time.time()
    span = trace.span(name=agent_name, input=input_data or {})
    try:
        yield span
        span.update(metadata={"duration_sec": round(time.time() - start, 3)})
    except Exception as e:
        span.update(metadata={"duration_sec": round(time.time() - start, 3), "error": str(e)})
        raise
