"""ApplicationProvider interface — the seam for how a job gets applied to.

V1 ships `LinkedInEasyApplyProvider` (assisted; human presses Submit) and a `ManualProvider`
(just opens the job URL). Both create the same `applications` row, differing only by
`apply_method`, so replacing manual with automation later requires no schema or business-logic
change. Auto-submit is a future provider *behaviour*, gated by config + the kill switch — never
enabled in V1. See docs/ARCHITECTURE.md §6 and docs/SAFETY.md.

This is an interface stub — implementations land in Phase 4.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from jobhunt.db.models import Job


@dataclass(slots=True)
class ApplyContext:
    """Runtime context for an application attempt (browser handle, resume, dry-run, etc.)."""

    resume_id: str | None = None
    dry_run: bool = True


@dataclass(slots=True)
class ApplyResult:
    started: bool
    submitted: bool
    message: str = ""


@runtime_checkable
class ApplicationProvider(Protocol):
    name: str

    def can_handle(self, job: Job) -> bool:
        ...

    def start_application(self, job: Job, ctx: ApplyContext) -> ApplyResult:
        """Open the application for human review. MUST NOT auto-submit in V1."""
        ...
