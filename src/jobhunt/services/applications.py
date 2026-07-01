"""Application tracking service."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt.db.models import Application, ApplicationEvent, Job
from jobhunt.enums import ApplicationStatus


def mark_applied(db: Session, job_id, *, method: str) -> Application:
    """Create (or update) an application as applied. Used by the manual-apply dashboard action."""
    app = db.execute(
        select(Application).where(Application.job_id == job_id)
    ).scalars().first()
    now = datetime.now(UTC)
    if app is None:
        app = Application(
            job_id=job_id,
            status=ApplicationStatus.APPLIED,
            apply_method=method,
            submitted_at=now,
        )
        db.add(app)
        db.flush()
        from_status = None
    else:
        from_status = app.status
        app.status = ApplicationStatus.APPLIED
        app.apply_method = method
        app.submitted_at = now
    db.add(
        ApplicationEvent(
            application_id=app.id, from_status=from_status, to_status=ApplicationStatus.APPLIED
        )
    )
    db.flush()
    return app


def list_applications(db: Session) -> list[tuple[Application, Job]]:
    rows = db.execute(
        select(Application, Job).join(Job, Application.job_id == Job.id)
        .order_by(Application.updated_at.desc())
    ).all()
    return [(a, j) for a, j in rows]
