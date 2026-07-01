"""Command-line entrypoint.

Commands:
  check-config   validate config.yaml and .env
  login          one-time interactive LinkedIn login (saves the browser session)
  scrape         enqueue a scrape task, or run one inline with --run
  worker         run the task-queue worker in the foreground
  serve          run the API / dashboard (with background scheduler + worker)
"""

from __future__ import annotations

import argparse
import os

from jobhunt.core.config import get_config, get_settings
from jobhunt.core.logging import configure_logging, get_logger


def _log():
    configure_logging(get_settings().log_level)
    return get_logger("jobhunt.cli")


def _check_config() -> int:
    log = _log()
    config = get_config()
    log.info("Config OK: %d search(es); dry_run=%s", len(config.searches), config.safety.dry_run)
    settings = get_settings()
    missing = [
        name
        for name, val in (
            ("ANTHROPIC_API_KEY", settings.anthropic_api_key),
            ("GEMINI_API_KEY", settings.gemini_api_key),
        )
        if not val
    ]
    if missing:
        log.warning("Missing secrets (needed from Phase 3 onward): %s", ", ".join(missing))
    return 0


def _login(account: str) -> int:
    log = _log()
    from jobhunt.sources.linkedin.session import login

    ok = login(account=account)
    log.info("Login (%s) %s", account, "succeeded" if ok else "did not complete")
    return 0 if ok else 1


def _scrape(search: str | None, run_inline: bool) -> int:
    log = _log()
    from jobhunt.db.session import SessionLocal
    from jobhunt.enums import TaskType
    from jobhunt.tasks import queue

    db = SessionLocal()
    try:
        if run_inline:
            from jobhunt.tasks.handlers import handle_scrape

            handle_scrape(db, {"search": search} if search else {})
            log.info("Inline scrape finished")
        else:
            task = queue.enqueue(db, task_type=TaskType.SCRAPE, payload={"search": search})
            db.commit()
            log.info("Enqueued scrape task %s (run `jobhunt worker` to process)", task.id)
    finally:
        db.close()
    return 0


def _resume_add(file: str, name: str, not_master: bool) -> int:
    log = _log()
    from jobhunt.db.session import SessionLocal
    from jobhunt.services import resumes

    db = SessionLocal()
    try:
        r = resumes.add_resume(db, name=name, file_path=file, make_master=not not_master)
        db.commit()
        log.info("Added resume %r (master=%s, %d chars)", r.name, r.is_master,
                 len(r.raw_text or ""))
    finally:
        db.close()
    return 0


def _score(all_unscored: bool) -> int:
    log = _log()
    from sqlalchemy import select

    from jobhunt.db.models import Job
    from jobhunt.db.session import SessionLocal
    from jobhunt.enums import PipelineStatus
    from jobhunt.llm.router import get_router
    from jobhunt.services.scoring import score_and_store

    db = SessionLocal()
    try:
        stmt = select(Job)
        if all_unscored:
            stmt = stmt.where(Job.pipeline_status != PipelineStatus.SCORED)
        jobs = list(db.execute(stmt).scalars())
        router = get_router()
        for job in jobs:
            score_and_store(db, job, router)
            db.commit()
        log.info("Scored %d job(s)", len(jobs))
    finally:
        db.close()
    return 0


def _worker() -> int:
    import threading

    from jobhunt.tasks.worker import run_forever

    stop = threading.Event()
    try:
        run_forever(stop)
    except KeyboardInterrupt:
        stop.set()
    return 0


def _serve(host: str, port: int, reload: bool) -> int:
    import uvicorn

    os.environ.setdefault("JOBHUNT_BACKGROUND", "1")
    uvicorn.run("jobhunt.main:app", host=host, port=port, reload=reload)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="jobhunt")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check-config", help="Validate config.yaml and .env")
    lp = sub.add_parser("login", help="One-time interactive LinkedIn login")
    lp.add_argument(
        "--account",
        choices=["scrape", "apply"],
        default="scrape",
        help="scrape=throwaway account for searching; apply=main account for applying",
    )
    sub.add_parser("worker", help="Run the task-queue worker (foreground)")

    sp = sub.add_parser("scrape", help="Enqueue (or run) a scrape")
    sp.add_argument("--search", help="Configured search name (default: first)")
    sp.add_argument("--run", action="store_true", help="Run inline now instead of enqueuing")

    ra = sub.add_parser("resume", help="Resume management")
    ra_sub = ra.add_subparsers(dest="resume_cmd", required=True)
    ra_add = ra_sub.add_parser("add", help="Add a resume (.txt/.md/.pdf) and set as master")
    ra_add.add_argument("--file", required=True, help="Path to the resume file")
    ra_add.add_argument("--name", required=True, help="A label for this version")
    ra_add.add_argument("--not-master", action="store_true", help="Don't set as master")

    sc = sub.add_parser("score", help="Score jobs against the master resume (inline)")
    sc.add_argument("--all", action="store_true", help="Only score not-yet-scored jobs")

    serve = sub.add_parser("serve", help="Run the API / dashboard")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")

    args = parser.parse_args()
    if args.command == "check-config":
        return _check_config()
    if args.command == "login":
        return _login(args.account)
    if args.command == "worker":
        return _worker()
    if args.command == "scrape":
        return _scrape(args.search, args.run)
    if args.command == "resume":
        return _resume_add(args.file, args.name, args.not_master)
    if args.command == "score":
        return _score(args.all)
    if args.command == "serve":
        return _serve(args.host, args.port, args.reload)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
