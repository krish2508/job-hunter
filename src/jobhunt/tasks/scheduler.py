"""APScheduler wiring — periodically enqueues scrape tasks per configured search."""

from __future__ import annotations

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from jobhunt.core.config import get_config
from jobhunt.core.logging import get_logger
from jobhunt.db.session import SessionLocal
from jobhunt.enums import TaskType
from jobhunt.tasks import queue

log = get_logger("jobhunt.scheduler")


def enqueue_scheduled_scrapes() -> int:
    """Enqueue one scrape task per configured search. Returns how many were enqueued."""
    config = get_config()
    db = SessionLocal()
    try:
        for sc in config.searches:
            queue.enqueue(db, task_type=TaskType.SCRAPE, payload={"search": sc.name})
        db.commit()
        log.info("Enqueued %d scheduled scrape(s)", len(config.searches))
        return len(config.searches)
    finally:
        db.close()


def build_scheduler() -> BackgroundScheduler:
    config = get_config()
    tz = config.safety.pacing.working_hours.tz
    scheduler = BackgroundScheduler(timezone=tz)
    scheduler.add_job(
        enqueue_scheduled_scrapes,
        CronTrigger.from_crontab(config.schedule.scrape_cron, timezone=tz),
        id="scheduled_scrapes",
        replace_existing=True,
    )
    return scheduler
