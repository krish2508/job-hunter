"""Ingest service — turn scraped RawJobs into deduplicated rows.

Responsibilities (docs/ARCHITECTURE.md §5, docs/DATA_MODEL.md "Deduplication"):
  - compute each job's fingerprint;
  - upsert: insert new jobs; for jobs already seen, bump `last_seen_at` and refresh volatile
    fields only (never reset scores / interest / application state);
  - record a `scrape_runs` row and an `audit_log` entry.

Pure of Playwright — operates on `RawJob` values, so it is fully testable with synthetic input.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt.core import audit
from jobhunt.db.models import Job, ScrapeRun
from jobhunt.enums import PipelineStatus
from jobhunt.pipeline.dedup import fingerprint
from jobhunt.sources.base import RawJob


@dataclass(slots=True)
class IngestResult:
    found: int
    new: int
    updated: int
    new_job_ids: list[str]


def _apply_volatile_fields(job: Job, raw: RawJob) -> None:
    """Fields that may legitimately change between scrapes of the same posting."""
    job.title = raw.title
    job.company = raw.company
    job.location = raw.location
    job.url = raw.url
    job.easy_apply = raw.easy_apply
    job.apply_url = raw.apply_url
    if raw.description_raw is not None:
        job.description_raw = raw.description_raw
    if raw.raw_payload is not None:
        job.raw_payload = raw.raw_payload


def ingest_jobs(
    session: Session,
    *,
    source: str,
    raw_jobs: list[RawJob],
    search_params: dict | None = None,
) -> IngestResult:
    """Upsert a batch of scraped jobs and write a scrape_runs row."""
    now = datetime.now(UTC)
    run = ScrapeRun(
        source=source,
        search_params=search_params,
        status="running",
        jobs_found=len(raw_jobs),
    )
    session.add(run)
    session.flush()

    new_ids: list[str] = []
    updated = 0
    try:
        for raw in raw_jobs:
            fp = fingerprint(source, raw.external_id, raw.title, raw.company, raw.location)
            existing = session.execute(
                select(Job).where(Job.source == source, Job.fingerprint == fp)
            ).scalar_one_or_none()

            if existing is None:
                job = Job(
                    source=source,
                    external_id=raw.external_id,
                    fingerprint=fp,
                    pipeline_status=PipelineStatus.DISCOVERED,
                    first_seen_at=now,
                    last_seen_at=now,
                )
                _apply_volatile_fields(job, raw)
                session.add(job)
                session.flush()
                new_ids.append(str(job.id))
            else:
                existing.last_seen_at = now
                _apply_volatile_fields(existing, raw)
                updated += 1

        run.status = "done"
        run.jobs_new = len(new_ids)
        run.finished_at = datetime.now(UTC)
        audit.record(
            session,
            action=audit.ACTION_SCRAPE,
            target_type="scrape_run",
            target_id=str(run.id),
            detail={"found": len(raw_jobs), "new": len(new_ids), "updated": updated},
        )
    except Exception as exc:  # noqa: BLE001 - record failure on the run, then re-raise
        run.status = "failed"
        run.error = str(exc)[:4000]
        run.finished_at = datetime.now(UTC)
        raise

    return IngestResult(
        found=len(raw_jobs), new=len(new_ids), updated=updated, new_job_ids=new_ids
    )
