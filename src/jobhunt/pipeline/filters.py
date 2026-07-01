"""Hard filters — cheap, deterministic dealbreaker rejection BEFORE any LLM scoring call
(docs/ARCHITECTURE.md §5, docs/CONFIG.md). Returns the list of fired dealbreakers; empty = pass.

Pure and unit-tested. Ambiguous cases (e.g. visa sponsorship buried in prose) are left to a future
LLM `classify_dealbreakers` step; here we only apply what we can decide from structured fields.
"""

from __future__ import annotations

from jobhunt.core.config import HardFilters
from jobhunt.db.models import Job


def _contains_any(haystack: str | None, needles: list[str]) -> str | None:
    if not haystack:
        return None
    low = haystack.casefold()
    for n in needles:
        if n and n.casefold() in low:
            return n
    return None


def evaluate_hard_filters(job: Job, hf: HardFilters) -> list[str]:
    """Return human-readable reasons the job is a dealbreaker (empty list = passes filters)."""
    fired: list[str] = []

    company_hit = _contains_any(job.company, hf.excluded_companies)
    if company_hit:
        fired.append(f"excluded company: {company_hit}")

    title_hit = _contains_any(job.title, hf.excluded_title_keywords)
    if title_hit:
        fired.append(f"excluded title keyword: {title_hit}")

    if hf.require_remote and job.remote_type not in ("remote", None):
        fired.append("not remote")

    if hf.blocked_locations and _contains_any(job.location, hf.blocked_locations):
        fired.append(f"blocked location: {job.location}")

    if hf.allowed_locations and job.location:
        if not _contains_any(job.location, hf.allowed_locations) and job.remote_type != "remote":
            fired.append(f"location not allowed: {job.location}")

    if hf.min_salary is not None and job.salary_max is not None:
        if float(job.salary_max) < hf.min_salary:
            fired.append(f"salary below minimum ({job.salary_max} < {hf.min_salary})")

    if hf.seniority_in and job.seniority:
        if job.seniority.casefold() not in [s.casefold() for s in hf.seniority_in]:
            fired.append(f"seniority not in {hf.seniority_in}: {job.seniority}")

    return fired
