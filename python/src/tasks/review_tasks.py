"""
Celery 异步审查任务。
"""

from __future__ import annotations

import logging
import traceback
from datetime import datetime

from ..celery_app import celery_app
from ..pipeline.graph import create_review_pipeline
from ..pipeline.state import CodeReviewState, ReviewStatus

logger = logging.getLogger(__name__)

# 内存结果存储（生产环境应使用 Redis/backend）
_task_results: dict[str, dict] = {}


def get_task_result(task_id: str) -> dict | None:
    return _task_results.get(task_id)


def set_task_result(task_id: str, data: dict) -> None:
    _task_results[task_id] = data


@celery_app.task(bind=True, max_retries=2)
def run_review_async(self, review_id: str, raw_code: str, language: str = "", with_human_review: bool = False):
    """
    异步执行代码审查流水线。

    Args:
        review_id: 审查任务 ID
        raw_code: 代码文本
        language: 编程语言
        with_human_review: 是否启用人机协同（异步模式下默认关闭）
    """
    logger.info("[Celery] 开始异步审查 task_id=%s", review_id)
    set_task_result(review_id, {"status": "STARTED", "started_at": datetime.utcnow().isoformat()})

    try:
        pipeline = create_review_pipeline(
            with_human_review=with_human_review,
            with_checkpointing=True,
        )

        initial_state = CodeReviewState(
            review_id=review_id,
            raw_code=raw_code,
            language=language,
            status=ReviewStatus.IN_PROGRESS,
        )

        config = {"configurable": {"thread_id": review_id}}
        result = pipeline.invoke(initial_state.model_dump(), config=config)
        state = CodeReviewState(**result)

        result_data = {
            "status": "SUCCESS",
            "finished_at": datetime.utcnow().isoformat(),
            "review_id": review_id,
            "language": state.language,
            "units_count": len(state.code_units),
            "issue_summary": state.issue_summary,
            "overall_severity": state.overall_severity.value,
            "overall_compliance": state.overall_compliance.value,
            "issue_findings": [f.model_dump() for f in state.issue_findings],
            "standard_findings": [f.model_dump() for f in state.standard_findings],
            "missing_standards": state.missing_standards,
            "suggestions": [s.model_dump() for s in state.suggestions],
            "needs_human_review": state.needs_human_review,
        }
        set_task_result(review_id, result_data)
        logger.info("[Celery] 审查完成 task_id=%s", review_id)
        return result_data

    except Exception as exc:
        logger.error("[Celery] 审查失败 task_id=%s: %s", review_id, exc)
        error_data = {
            "status": "FAILURE",
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "finished_at": datetime.utcnow().isoformat(),
        }
        set_task_result(review_id, error_data)
        raise self.retry(exc=exc, countdown=10)
