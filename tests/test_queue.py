from datetime import UTC

from jobhunt.enums import TaskStatus, TaskType
from jobhunt.tasks import queue


def test_enqueue_and_claim(db):
    task = queue.enqueue(db, task_type=TaskType.SCRAPE, payload={"search": "x"})
    assert task.status == TaskStatus.PENDING

    claimed = queue.claim_one(db, "w1")
    assert claimed is not None and claimed.id == task.id
    assert claimed.status == TaskStatus.RUNNING
    assert claimed.attempts == 1
    assert claimed.locked_by == "w1"


def test_complete(db):
    queue.enqueue(db, task_type=TaskType.SCRAPE, payload={})
    task = queue.claim_one(db, "w1")
    queue.complete(db, task)
    assert task.status == TaskStatus.DONE
    assert task.locked_by is None


def test_fail_schedules_retry(db):
    from datetime import datetime

    queue.enqueue(db, task_type=TaskType.SCRAPE, payload={}, max_attempts=2)
    task = queue.claim_one(db, "w1")  # attempts -> 1
    queue.fail(db, task, "boom")
    assert task.status == TaskStatus.PENDING  # 1 < 2 → retry scheduled
    assert task.last_error == "boom"
    assert task.scheduled_at > datetime.now(UTC)  # backed off into the future


def test_fail_gives_up_at_max(db):
    queue.enqueue(db, task_type=TaskType.SCRAPE, payload={}, max_attempts=1)
    task = queue.claim_one(db, "w1")  # attempts -> 1
    queue.fail(db, task, "boom")
    assert task.status == TaskStatus.FAILED  # 1 >= 1 → give up
