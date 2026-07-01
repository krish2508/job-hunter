"""PostgreSQL-backed task queue.

Workers claim a single pending task with `SELECT … FOR UPDATE SKIP LOCKED` so multiple workers
never grab the same row (docs/ARCHITECTURE.md §7). No Redis/Celery needed.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt.db.models import Task
from jobhunt.enums import TaskStatus


def enqueue(
    session: Session,
    *,
    task_type: str,
    payload: dict | None = None,
    scheduled_at: datetime | None = None,
    max_attempts: int = 3,
) -> Task:
    task = Task(
        task_type=task_type,
        payload=payload,
        status=TaskStatus.PENDING,
        max_attempts=max_attempts,
        scheduled_at=scheduled_at or datetime.now(UTC),
    )
    session.add(task)
    session.flush()
    return task


def claim_one(session: Session, worker_id: str) -> Task | None:
    """Atomically claim the oldest due pending task, or return None."""
    now = datetime.now(UTC)
    stmt = (
        select(Task)
        .where(Task.status == TaskStatus.PENDING, Task.scheduled_at <= now)
        .order_by(Task.scheduled_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    task = session.execute(stmt).scalar_one_or_none()
    if task is None:
        return None
    task.status = TaskStatus.RUNNING
    task.attempts += 1
    task.locked_at = now
    task.locked_by = worker_id
    session.flush()
    return task


def complete(session: Session, task: Task) -> None:
    task.status = TaskStatus.DONE
    task.locked_at = None
    task.locked_by = None
    task.last_error = None
    session.flush()


def fail(session: Session, task: Task, error: str, *, backoff_base_sec: int = 60) -> None:
    """Mark failed; retry with exponential backoff until max_attempts is exhausted."""
    task.last_error = error[:4000]
    task.locked_at = None
    task.locked_by = None
    if task.attempts >= task.max_attempts:
        task.status = TaskStatus.FAILED
    else:
        delay = backoff_base_sec * (2 ** (task.attempts - 1))
        task.status = TaskStatus.PENDING
        task.scheduled_at = datetime.now(UTC) + timedelta(seconds=delay)
    session.flush()
