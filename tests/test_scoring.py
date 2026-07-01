import json

from jobhunt.core.config import ScoringConfig
from jobhunt.db.models import Job
from jobhunt.enums import Bucket
from jobhunt.llm.base import LLMResponse, LLMTask
from jobhunt.pipeline.scoring import bucket_for, needs_deep, score_job


def test_bucket_for():
    sc = ScoringConfig()
    assert bucket_for(90, sc.buckets) == Bucket.EXCELLENT
    assert bucket_for(75, sc.buckets) == Bucket.GOOD
    assert bucket_for(55, sc.buckets) == Bucket.REVIEW
    assert bucket_for(10, sc.buckets) == Bucket.SKIP


def test_needs_deep_boundary_and_tier():
    sc = ScoringConfig()
    # excellent/good always deep
    assert needs_deep(90, Bucket.EXCELLENT, sc)
    # near a threshold (good=70, band=5) → deep even if review bucket
    assert needs_deep(67, Bucket.REVIEW, sc)
    # solidly in skip, far from thresholds → no deep
    assert not needs_deep(20, Bucket.SKIP, sc)


class _FakeRouter:
    """Records calls and returns canned JSON per task."""

    def __init__(self, fast, deep):
        self.fast, self.deep = fast, deep
        self.calls = []

    def complete(self, task, *, system, prompt, json_schema=None, max_tokens=1024):
        self.calls.append(task)
        payload = self.deep if task == LLMTask.SCORE_DEEP else self.fast
        return LLMResponse(text=json.dumps(payload), model="fake")


def _job():
    return Job(title="Python Engineer", company="Acme", location="India",
               source="linkedin", url="u", fingerprint="f", description_text="Build APIs")


def test_score_job_single_stage_for_low_score():
    sc = ScoringConfig()
    fast = {"overall_score": 20, "sub_scores": {"skills": 20, "seniority": 20, "comp": 20,
            "location": 20}, "rationale": "weak"}
    router = _FakeRouter(fast, {})
    result = score_job(router, "my resume", _job(), sc)
    assert result.overall == 20 and result.bucket == Bucket.SKIP
    assert router.calls == [LLMTask.SCORE_FAST]  # no deep pass


def test_score_job_runs_deep_for_top_tier():
    sc = ScoringConfig()
    fast = {"overall_score": 88, "sub_scores": {"skills": 90, "seniority": 80, "comp": 85,
            "location": 95}, "rationale": "strong"}
    deep = {"overall_score": 91, "sub_scores": {"skills": 95, "seniority": 85, "comp": 88,
            "location": 96}, "rationale": "verified strong"}
    router = _FakeRouter(fast, deep)
    result = score_job(router, "resume", _job(), sc)
    assert LLMTask.SCORE_DEEP in router.calls
    assert result.overall == 91 and result.bucket == Bucket.EXCELLENT
    assert result.model_used == "score_deep"
