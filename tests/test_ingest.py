from sqlalchemy import func, select

from jobhunt.core import audit
from jobhunt.db.models import AuditLog, Job, ScrapeRun
from jobhunt.services.ingest import ingest_jobs
from jobhunt.sources.base import RawJob


def _sample() -> list[RawJob]:
    return [
        RawJob(
            source="linkedin",
            external_id="100",
            url="https://www.linkedin.com/jobs/view/100",
            title="Python Engineer",
            company="Acme",
            location="Remote",
            easy_apply=True,
            description_raw="Build things.",
            raw_payload={"detail": {"x": 1}},
        ),
        RawJob(
            source="linkedin",
            external_id="200",
            url="https://www.linkedin.com/jobs/view/200",
            title="Backend Engineer",
            company="Globex",
            location="NYC",
            easy_apply=False,
            apply_url="https://globex.com/apply",
            raw_payload={"detail": {"x": 2}},
        ),
    ]


def _count(db, model) -> int:
    return int(db.execute(select(func.count()).select_from(model)).scalar_one())


def test_ingest_stores_jobs_with_flags_and_payload(db):
    before = _count(db, Job)
    result = ingest_jobs(db, source="linkedin", raw_jobs=_sample(), search_params={"s": "t"})

    assert result.found == 2 and result.new == 2 and result.updated == 0
    assert _count(db, Job) == before + 2

    easy = db.execute(select(Job).where(Job.external_id == "100")).scalar_one()
    assert easy.easy_apply is True
    assert easy.apply_url is None
    assert easy.raw_payload == {"detail": {"x": 1}}

    ext = db.execute(select(Job).where(Job.external_id == "200")).scalar_one()
    assert ext.easy_apply is False
    assert ext.apply_url == "https://globex.com/apply"


def test_reingest_dedupes_and_bumps_last_seen(db):
    ingest_jobs(db, source="linkedin", raw_jobs=_sample())
    job = db.execute(select(Job).where(Job.external_id == "100")).scalar_one()
    seen1 = job.last_seen_at
    total_after_first = _count(db, Job)

    second = ingest_jobs(db, source="linkedin", raw_jobs=_sample())
    assert second.new == 0 and second.updated == 2
    assert _count(db, Job) == total_after_first  # no duplicates created

    db.refresh(job)
    assert job.last_seen_at >= seen1


def test_ingest_writes_scrape_run_and_audit(db):
    runs_before = _count(db, ScrapeRun)
    ingest_jobs(db, source="linkedin", raw_jobs=_sample())

    run = db.execute(select(ScrapeRun).order_by(ScrapeRun.started_at.desc())).scalars().first()
    assert run.status == "done" and run.jobs_found == 2 and run.jobs_new == 2
    assert _count(db, ScrapeRun) == runs_before + 1

    audits = db.execute(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == audit.ACTION_SCRAPE)
    ).scalar_one()
    assert audits >= 1
