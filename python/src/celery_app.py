"""
Celery 异步任务配置 — 支持代码审查的异步执行。
"""

from __future__ import annotations

import os

from celery import Celery

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "code_review",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["src.tasks.review_tasks"],
)

# 自动发现任务（支持从项目根目录或 python/ 目录启动）
try:
    celery_app.autodiscover_tasks(["src"])
except Exception:
    pass

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 分钟超时
    worker_prefetch_multiplier=1,
)
