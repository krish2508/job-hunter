"""Jobs dashboard — list (search/filter/sort), detail, and manual-apply action."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from jobhunt.db.models import Application, Job, JobScore
from jobhunt.db.session import get_session
from jobhunt.enums import ApplyMethod
from jobhunt.services.applications import mark_applied
from jobhunt.web.templates import templates

router = APIRouter()

_SORTS = {
    "score": JobScore.overall_score.desc().nullslast(),
    "recent": Job.last_seen_at.desc(),
    "company": Job.company.asc(),
}


def _query(db: Session, *, bucket, interest, easy, q, sort):
    latest = JobScore.is_latest.is_(True)
    stmt = select(Job, JobScore).outerjoin(JobScore, (JobScore.job_id == Job.id) & latest)
    if bucket:
        stmt = stmt.where(JobScore.bucket == bucket)
    if interest:
        stmt = stmt.where(Job.interest == interest)
    if easy == "yes":
        stmt = stmt.where(Job.easy_apply.is_(True))
    elif easy == "no":
        stmt = stmt.where(Job.easy_apply.is_(False))
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Job.title.ilike(like), Job.company.ilike(like)))
    stmt = stmt.order_by(_SORTS.get(sort, _SORTS["score"]))
    return db.execute(stmt.limit(500)).all()


@router.get("/")
@router.get("/jobs")
def jobs_list(
    request: Request,
    bucket: str = "",
    interest: str = "",
    easy: str = "",
    q: str = "",
    sort: str = "score",
    db: Session = Depends(get_session),
):
    rows = _query(db, bucket=bucket, interest=interest, easy=easy, q=q, sort=sort)
    ctx = {
        "request": request,
        "rows": rows,
        "filters": {"bucket": bucket, "interest": interest, "easy": easy, "q": q, "sort": sort},
    }
    # HTMX request → return just the table fragment for live filtering.
    template = "_jobs_table.html" if request.headers.get("hx-request") else "jobs.html"
    return templates.TemplateResponse(request, template, ctx)


@router.get("/jobs/{job_id}")
def job_detail(request: Request, job_id: str, db: Session = Depends(get_session)):
    job = db.get(Job, job_id)
    if job is None:
        return RedirectResponse("/jobs", status_code=303)
    score = db.execute(
        select(JobScore).where(JobScore.job_id == job.id, JobScore.is_latest.is_(True))
    ).scalars().first()
    application = db.execute(
        select(Application).where(Application.job_id == job.id)
    ).scalars().first()
    return templates.TemplateResponse(
        request,
        "job_detail.html",
        {"job": job, "score": score, "application": application},
    )


@router.post("/jobs/{job_id}/mark-applied")
def job_mark_applied(job_id: str, method: str = Form("manual"), db: Session = Depends(get_session)):
    valid = ApplyMethod.MANUAL if method != "easy_apply" else ApplyMethod.EASY_APPLY
    mark_applied(db, job_id, method=valid)
    db.commit()
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)
