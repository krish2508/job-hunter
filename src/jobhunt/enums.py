"""Domain enums.

These are `str`-valued so they serialize cleanly and are stored as plain strings in the
database (validation happens at the application layer). This deliberately avoids native
PostgreSQL enum types, which make migrations painful when values change — see
docs/DATA_MODEL.md.
"""

from enum import StrEnum


class Source(StrEnum):
    LINKEDIN = "linkedin"
    # future: INDEED = "indeed", ...


class PipelineStatus(StrEnum):
    DISCOVERED = "discovered"
    PARSED = "parsed"
    SCORED = "scored"


class Interest(StrEnum):
    UNDECIDED = "undecided"
    SHORTLISTED = "shortlisted"
    SKIPPED = "skipped"


class Bucket(StrEnum):
    EXCELLENT = "excellent"
    GOOD = "good"
    REVIEW = "review"
    SKIP = "skip"


class RemoteType(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class ApplyMethod(StrEnum):
    EASY_APPLY = "easy_apply"
    MANUAL = "manual"
    EXTERNAL = "external"  # reserved for future ATS providers


class ApplicationStatus(StrEnum):
    APPLYING = "applying"
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    FAILED = "failed"


class TaskType(StrEnum):
    SCRAPE = "scrape"
    SCORE = "score"
    # future: APPLY_PREP = "apply_prep", OUTREACH = "outreach"


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
