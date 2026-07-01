"""Audit log helper — every automated action is recorded (docs/SAFETY.md §5)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from jobhunt.db.models import AuditLog

# Canonical action names (also used by the safety daily-cap counter).
ACTION_SCRAPE = "scrape.run"
ACTION_SCRAPE_DRYRUN = "scrape.dry_run"
ACTION_DETAIL_FETCH = "job.detail_fetch"
ACTION_EASY_APPLY = "easy_apply.launch"


def record(
    session: Session,
    *,
    action: str,
    actor: str = "system",
    target_type: str | None = None,
    target_id: str | None = None,
    detail: dict | None = None,
) -> AuditLog:
    """Insert an audit row. Caller controls the surrounding transaction/commit."""
    entry = AuditLog(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail,
    )
    session.add(entry)
    session.flush()
    return entry
