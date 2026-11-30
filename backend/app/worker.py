"""Celery app (decision 0010). Run with: celery -A app.worker worker"""

import uuid

from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery("librarian", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)


@celery_app.task(name="librarian.ping")
def ping(user_id: str, job_id: str) -> dict[str, str]:
    """Smoke-test task. Every task takes user_id and job_id (decision 0004)."""
    return {"user_id": str(uuid.UUID(user_id)), "job_id": job_id, "status": "pong"}
