"""Scrape runs + activity log + applications views."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt.db.models import AuditLog, ScrapeRun
from jobhunt.db.session import get_session
from jobhunt.services.applications import list_applications
from jobhunt.web.templates import templates

router = APIRouter()


@router.get("/runs")
def runs(request: Request, db: Session = Depends(get_session)):
    scrape_runs = db.execute(
        select(ScrapeRun).order_by(ScrapeRun.started_at.desc()).limit(50)
    ).scalars().all()
    audit = db.execute(
        select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)
    ).scalars().all()
    return templates.TemplateResponse(
        request, "runs.html", {"runs": scrape_runs, "audit": audit}
    )


@router.get("/applications")
def applications(request: Request, db: Session = Depends(get_session)):
    return templates.TemplateResponse(
        request, "applications.html", {"rows": list_applications(db)}
    )
