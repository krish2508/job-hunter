"""FastAPI application factory.

V1 Phase 1: minimal skeleton — loads config, configures logging, exposes health checks.
The scheduler and task-queue worker are wired here in Phase 2; the dashboard routes in Phase 3.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from jobhunt.core.config import get_config, get_settings
from jobhunt.core.logging import configure_logging, get_logger
from jobhunt.web.routes import health, jobs, runs


def _background_enabled() -> bool:
    """Worker + scheduler only run when explicitly enabled (so tests don't spawn threads)."""
    return os.environ.get("JOBHUNT_BACKGROUND", "0") == "1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    log = get_logger("jobhunt")
    config = get_config()  # validates config.yaml at startup; fails fast if invalid
    log.info(
        "JobHunt starting — %d search(es) configured, dry_run=%s, kill_switch=%s",
        len(config.searches),
        config.safety.dry_run,
        config.safety.kill_switch,
    )

    scheduler = None
    worker_stop = None
    if _background_enabled():
        from jobhunt.tasks.scheduler import build_scheduler
        from jobhunt.tasks.worker import start_in_thread

        scheduler = build_scheduler()
        scheduler.start()
        _, worker_stop = start_in_thread()
        log.info("Background scheduler + worker started")

    yield

    if scheduler is not None:
        scheduler.shutdown(wait=False)
    if worker_stop is not None:
        worker_stop.set()
    log.info("JobHunt shutting down")


def create_app() -> FastAPI:
    app = FastAPI(title="JobHunt", version="0.1.0", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(jobs.router)
    app.include_router(runs.router)
    return app


app = create_app()
