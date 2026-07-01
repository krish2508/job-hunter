import json

from sqlalchemy import func, select

from jobhunt.db.models import Job, JobScore, Resume
from jobhunt.enums import Bucket, Interest, PipelineStatus
from jobhunt.llm.base import LLMResponse
from jobhunt.services.scoring import latest_score, score_and_store


class _FakeRouter:
    def __init__(self, payload):
        self.payload = payload

    def complete(self, task, *, system, prompt, json_schema=None, max_tokens=1024):
        return LLMResponse(text=json.dumps(self.payload), model="fake")


def _make_job(db) -> Job:
    job = Job(source="linkedin", url="u", fingerprint="fp-" + str(id(db)),
              title="Python Engineer", company="Acme", location="India",
              description_text="Build APIs")
    db.add(job)
    db.add(Resume(name="master", is_master=True, raw_text="Python, FastAPI, 5 years"))
    db.flush()
    return job


def test_score_and_store_writes_latest_and_sets_interest(db):
    job = _make_job(db)
    router = _FakeRouter({"overall_score": 88, "sub_scores": {"skills": 90, "seniority": 80,
                          "comp": 85, "location": 95}, "rationale": "strong"})
    score = score_and_store(db, job, router)
    assert score.is_latest is True
    assert score.bucket == Bucket.EXCELLENT
    assert job.pipeline_status == PipelineStatus.SCORED
    assert job.interest == Interest.SHORTLISTED


def test_rescore_flips_is_latest(db):
    job = _make_job(db)
    r1 = _FakeRouter({"overall_score": 40, "sub_scores": {"skills": 40, "seniority": 40,
                      "comp": 40, "location": 40}, "rationale": "meh"})
    score_and_store(db, job, r1)
    r2 = _FakeRouter({"overall_score": 90, "sub_scores": {"skills": 90, "seniority": 90,
                      "comp": 90, "location": 90}, "rationale": "great"})
    score_and_store(db, job, r2)

    latest = latest_score(db, job.id)
    assert latest.overall_score == 90
    # exactly one latest row, two total in history
    n_latest = db.execute(
        select(func.count()).select_from(JobScore)
        .where(JobScore.job_id == job.id, JobScore.is_latest.is_(True))
    ).scalar_one()
    n_total = db.execute(
        select(func.count()).select_from(JobScore).where(JobScore.job_id == job.id)
    ).scalar_one()
    assert n_latest == 1 and n_total == 2


def test_hard_filter_rejects_without_llm(db, monkeypatch):
    from jobhunt.core import config as cfg

    job = _make_job(db)
    job.company = "BlockedCo"

    base = cfg.get_config()
    base.hard_filters.excluded_companies = ["BlockedCo"]
    monkeypatch.setattr(cfg, "get_config", lambda: base)
    # also patch the reference imported into the scoring service module
    from jobhunt.services import scoring as scoring_mod
    monkeypatch.setattr(scoring_mod, "get_config", lambda: base)

    class _Boom:
        def complete(self, *a, **k):
            raise AssertionError("LLM must not be called when a hard filter fires")

    score = score_and_store(db, job, _Boom())
    assert score.bucket == Bucket.SKIP
    assert score.model_used == "filter"
    assert score.dealbreakers
