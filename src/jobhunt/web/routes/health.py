"""Health + readiness endpoints."""

from fastapi import APIRouter
from sqlalchemy import text

from jobhunt import __version__
from jobhunt.db.session import engine

router = APIRouter()


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@router.get("/ready")
def ready() -> dict:
    """Liveness of dependencies (DB). Returns degraded rather than raising."""
    db_ok = True
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - readiness check reports, never raises
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": db_ok}
