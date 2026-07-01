"""Scoring service — score a job against the master resume and persist the result.

Flow (docs/ARCHITECTURE.md §5): hard filters first (no LLM cost on dealbreakers) → two-stage rubric
scoring → write a `job_scores` row, flipping the previous `is_latest` so score history is preserved.
"""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from jobhunt.core.config import get_config
from jobhunt.core.logging import get_logger
from jobhunt.db.models import Job, JobScore
from jobhunt.enums import Bucket, Interest, PipelineStatus
from jobhunt.pipeline.filters import evaluate_hard_filters
from jobhunt.pipeline.scoring import PROMPT_VERSION, ScoreResult, bucket_for, score_job
from jobhunt.services import resumes

log = get_logger("jobhunt.scoring")

_INTEREST_FOR_BUCKET = {
    Bucket.EXCELLENT: Interest.SHORTLISTED,
    Bucket.GOOD: Interest.SHORTLISTED,
    Bucket.REVIEW: Interest.UNDECIDED,
    Bucket.SKIP: Interest.SKIPPED,
}


def score_and_store(db: Session, job: Job, router) -> JobScore:
    """Score one job and persist a latest JobScore row. `router` exposes `.complete(task, ...)`."""
    config = get_config()
    resume = resumes.get_master(db)
    if resume is None:
        raise RuntimeError("no master resume found — add one with `jobhunt resume add`")

    fired = evaluate_hard_filters(job, config.hard_filters)
    if fired:
        result = ScoreResult(
            overall=0,
            bucket=bucket_for(0, config.scoring.buckets),
            sub_scores={},
            rationale="Rejected by hard filters: " + "; ".join(fired),
            model_used="filter",
        )
        dealbreakers = fired
    else:
        resume_text = resume.raw_text or ""
        result = score_job(router, resume_text, job, config.scoring)
        dealbreakers = None

    # Flip the previous latest score for this (job, resume) to keep history.
    db.execute(
        update(JobScore)
        .where(
            JobScore.job_id == job.id,
            JobScore.resume_id == resume.id,
            JobScore.is_latest.is_(True),
        )
        .values(is_latest=False)
    )

    score = JobScore(
        job_id=job.id,
        resume_id=resume.id,
        overall_score=result.overall,
        bucket=result.bucket,
        sub_scores=result.sub_scores or None,
        dealbreakers=dealbreakers,
        rationale=result.rationale,
        model_used=result.model_used,
        prompt_version=PROMPT_VERSION,
        is_latest=True,
    )
    db.add(score)

    job.pipeline_status = PipelineStatus.SCORED
    job.interest = _INTEREST_FOR_BUCKET.get(result.bucket, Interest.UNDECIDED)
    db.flush()
    log.info("Scored job %s: %s (%d) via %s", job.id, result.bucket, result.overall,
             result.model_used)
    return score


def latest_score(db: Session, job_id) -> JobScore | None:
    return db.execute(
        select(JobScore).where(JobScore.job_id == job_id, JobScore.is_latest.is_(True))
    ).scalars().first()
