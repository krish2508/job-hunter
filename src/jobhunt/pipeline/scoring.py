"""Two-stage rubric scoring orchestration (docs/LLM_ROUTING.md).

Stage 1 (cheap, Haiku) scores every job that survives hard filters. Stage 2 (Sonnet) re-scores only
top-tier jobs or those near a bucket boundary. Bucketing is deterministic in code (from config
thresholds) so the bucket always agrees with config — we don't trust the model to bucket.

The bucketing and two-stage decision helpers are pure and unit-tested; `score_job` takes a Router
(or any object with the same `complete`) so it can be tested with a fake LLM.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from jobhunt.core.config import ScoringConfig
from jobhunt.core.logging import get_logger
from jobhunt.enums import Bucket
from jobhunt.llm.base import LLMTask

log = get_logger("jobhunt.scoring")

PROMPT_VERSION = "score-v1"

SCORE_SCHEMA = {
    "type": "object",
    "properties": {
        "overall_score": {"type": "integer"},
        "sub_scores": {
            "type": "object",
            "properties": {
                "skills": {"type": "integer"},
                "seniority": {"type": "integer"},
                "comp": {"type": "integer"},
                "location": {"type": "integer"},
            },
            "required": ["skills", "seniority", "comp", "location"],
            "additionalProperties": False,
        },
        "rationale": {"type": "string"},
    },
    "required": ["overall_score", "sub_scores", "rationale"],
    "additionalProperties": False,
}

_SYSTEM = (
    "You are a precise job-fit evaluator. Score how well a candidate's resume matches a job on a "
    "0-100 scale across four dimensions (skills, seniority, comp, location) and overall. Be "
    "calibrated and concise. Return ONLY the requested JSON."
)


@dataclass(slots=True)
class ScoreResult:
    overall: int
    bucket: str
    sub_scores: dict
    rationale: str
    model_used: str


def bucket_for(overall: int, thresholds) -> str:
    if overall >= thresholds.excellent:
        return Bucket.EXCELLENT
    if overall >= thresholds.good:
        return Bucket.GOOD
    if overall >= thresholds.review:
        return Bucket.REVIEW
    return Bucket.SKIP


def needs_deep(overall: int, bucket: str, scoring: ScoringConfig) -> bool:
    ts = scoring.two_stage
    if not ts.enabled:
        return False
    if bucket in ts.always_deep_for:
        return True
    thresholds = scoring.buckets
    for t in (thresholds.excellent, thresholds.good, thresholds.review):
        if abs(overall - t) <= ts.boundary_band:
            return True
    return False


def _build_prompt(resume_text: str, job, scoring: ScoringConfig) -> str:
    t = scoring.buckets
    return (
        f"RESUME:\n{resume_text[:6000]}\n\n"
        f"JOB:\nTitle: {job.title}\nCompany: {job.company}\nLocation: {job.location}\n"
        f"Remote: {job.remote_type}\nSeniority: {job.seniority}\n"
        f"Description:\n{(job.description_text or job.description_raw or '')[:6000]}\n\n"
        f"Rubric weights: {scoring.rubric_weights.model_dump()}\n"
        f"Bucket thresholds (overall_score): excellent>={t.excellent}, good>={t.good}, "
        f"review>={t.review}, else skip.\n"
        "Score skills, seniority, comp, location (0-100 each) and an overall 0-100, with a 2-3 "
        "sentence rationale explaining the fit and any gaps."
    )


def _parse(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.startswith("json"):
            text = text[4:]
        text = text.rsplit("```", 1)[0].strip()
    print("my tempo text",text)
    return json.loads(text)


def _clamp(v: int) -> int:
    return max(0, min(100, int(v)))


def score_job(router, resume_text: str, job, scoring: ScoringConfig) -> ScoreResult:
    """Run the two-stage scoring for one job. `router` must expose `.complete(task, ...)`."""
    prompt = _build_prompt(resume_text, job, scoring)

    fast = _parse(
        router.complete(
            LLMTask.SCORE_FAST, system=_SYSTEM, prompt=prompt, json_schema=SCORE_SCHEMA
        ).text
    )
    overall = _clamp(fast["overall_score"])
    bucket = bucket_for(overall, scoring.buckets)
    result = ScoreResult(
        overall, bucket, fast["sub_scores"], fast.get("rationale", ""), "score_fast"
    )

    if needs_deep(overall, bucket, scoring):
        deep = _parse(
            router.complete(
                LLMTask.SCORE_DEEP, system=_SYSTEM, prompt=prompt, json_schema=SCORE_SCHEMA
            ).text
        )
        overall = _clamp(deep["overall_score"])
        result = ScoreResult(
            overall,
            bucket_for(overall, scoring.buckets),
            deep["sub_scores"],
            deep.get("rationale", ""),
            "score_deep",
        )
    return result
