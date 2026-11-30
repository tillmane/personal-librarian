import uuid

from app.worker import celery_app, ping


def test_ping_task_runs_eagerly() -> None:
    celery_app.conf.task_always_eager = True
    uid = str(uuid.uuid4())
    result = ping.delay(uid, "job-ping").get()
    assert result == {"user_id": uid, "job_id": "job-ping", "status": "pong"}
