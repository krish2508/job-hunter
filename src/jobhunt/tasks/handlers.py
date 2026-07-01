"""Task handlers. Each maps a `task_type` to a function `(session, payload) -> None`."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy.orm import Session

from jobhunt.core import audit
from jobhunt.core.config import AppConfig, SearchConfig, get_config
from jobhunt.core.logging import get_logger
from jobhunt.core.safety import KillSwitchActive, OutsideWorkingHours, SafetyManager
from jobhunt.db.models import Job
from jobhunt.enums import TaskType
from jobhunt.services.ingest import ingest_jobs
from jobhunt.services.scoring import score_and_store
from jobhunt.sources.base import SearchParams
from jobhunt.sources.linkedin.search import build_search_url
from jobhunt.sources.linkedin.source import LinkedInSource
from jobhunt.tasks import queue

log = get_logger("jobhunt.tasks")


def _search_config(config: AppConfig, name: str | None) -> SearchConfig:
    if name:
        for s in config.searches:
            if s.name == name:
                return s
        raise ValueError(f"no configured search named {name!r}")
    if not config.searches:
        raise ValueError("no searches configured")
    return config.searches[0]


def _params(sc: SearchConfig) -> SearchParams:
    return SearchParams(
        keywords=sc.keywords,
        location=sc.location,
        remote=sc.remote,
        date_posted=sc.date_posted,
        experience_levels=sc.experience_levels,
        max_pages=sc.max_pages,
        max_jobs=sc.max_jobs,
    )


def handle_scrape(db: Session, payload: dict) -> None:
    config = get_config()
    safety = SafetyManager(config.safety)
    sc = _search_config(config, payload.get("search"))
    params = _params(sc)

    # Kill switch / working hours are soft skips (not failures): the scheduler retries later.
    try:
        safety.ensure_can(db, audit.ACTION_SCRAPE)
    except KillSwitchActive:
        log.warning("Kill switch active — skipping scrape %r", sc.name)
        return
    except OutsideWorkingHours:
        log.info("Outside working hours — skipping scrape %r", sc.name)
        return
    # (DailyCapExceeded also raises here and will be caught by the worker as a normal skip.)

    if config.safety.dry_run:
        url = build_search_url(params)
        audit.record(
            db,
            action=audit.ACTION_SCRAPE_DRYRUN,
            target_type="search",
            target_id=sc.name,
            detail={"url": url},
        )
        db.commit()
        log.info("[dry-run] would scrape %r → %s", sc.name, url)
        return

    source = LinkedInSource(db, safety, headful=config.safety.headful)
    raws = list(source.search(params))
    result = ingest_jobs(
        db,
        source="linkedin",
        raw_jobs=raws,
        search_params={"search": sc.name, "keywords": sc.keywords},
    )
    # Queue scoring for each newly-discovered job.
    for job_id in result.new_job_ids:
        queue.enqueue(db, task_type=TaskType.SCORE, payload={"job_id": job_id})
    db.commit()
    log.info(
        "Scrape %r done: found=%d new=%d updated=%d (queued %d for scoring)",
        sc.name,
        result.found,
        result.new,
        result.updated,
        len(result.new_job_ids),
    )


def handle_score(db: Session, payload: dict) -> None:
    from jobhunt.llm.router import get_router

    job_id = payload.get("job_id")
    job = db.get(Job, job_id)
    if job is None:
        log.warning("Score task: job %s not found", job_id)
        return
    score_and_store(db, job, get_router())
    db.commit()


HANDLERS: dict[str, Callable[[Session, dict], None]] = {
    TaskType.SCRAPE: handle_scrape,
    TaskType.SCORE: handle_score,
}
