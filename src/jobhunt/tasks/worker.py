"""Task-queue worker loop.

Claims one task at a time (SKIP LOCKED), dispatches to a handler, and marks done/failed.
Runs synchronously in its own thread/process so it can drive sync Playwright safely.
"""

from __future__ import annotations

import threading

from jobhunt.core.logging import get_logger
from jobhunt.db.models import Task
from jobhunt.db.session import SessionLocal
from jobhunt.tasks import queue
from jobhunt.tasks.handlers import HANDLERS

log = get_logger("jobhunt.worker")


def process_one(worker_id: str = "worker-1") -> bool:
    """Claim and run a single task. Returns True if a task was processed."""
    db = SessionLocal()
    try:
        task = queue.claim_one(db, worker_id)
        if task is None:
            db.rollback()
            return False
        db.commit()  # persist the RUNNING claim (releases the row lock)
        task_id = task.id
        try:
            handler = HANDLERS.get(task.task_type)
            if handler is None:
                raise ValueError(f"no handler for task_type {task.task_type!r}")
            handler(db, task.payload or {})
            queue.complete(db, task)
            db.commit()
            return True
        except Exception as exc:  # noqa: BLE001 - any handler error → fail/retry
            db.rollback()
            task = db.get(Task, task_id)
            if task is not None:
                queue.fail(db, task, repr(exc))
                db.commit()
            log.exception("Task %s failed: %r", task_id, exc)
            return True
    finally:
        db.close()


def run_forever(stop: threading.Event, *, idle_poll_sec: float = 2.0, worker_id: str = "worker-1"):
    log.info("Worker %s started", worker_id)
    while not stop.is_set():
        try:
            processed = process_one(worker_id)
        except Exception:  # noqa: BLE001 - never let the loop die on an unexpected error
            log.exception("Unexpected worker error")
            processed = False
        if not processed:
            stop.wait(idle_poll_sec)
    log.info("Worker %s stopped", worker_id)


def start_in_thread(worker_id: str = "worker-1") -> tuple[threading.Thread, threading.Event]:
    stop = threading.Event()
    thread = threading.Thread(
        target=run_forever, args=(stop,), kwargs={"worker_id": worker_id}, daemon=True
    )
    thread.start()
    return thread, stop
