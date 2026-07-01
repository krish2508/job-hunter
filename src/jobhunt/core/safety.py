"""Safety subsystem — the guardrails from docs/SAFETY.md.

Centralizes the rules that protect the LinkedIn account: kill switch, working-hours window,
per-day action caps, human-paced delays, and dry-run. Every browser action must pass through
`SafetyManager.ensure_can(...)` before it runs.

Daily caps are counted from `audit_log`, so they survive restarts and are visible in the dashboard.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from jobhunt.core.audit import (
    ACTION_DETAIL_FETCH,
    ACTION_EASY_APPLY,
    ACTION_SCRAPE,
)
from jobhunt.core.config import SafetyConfig
from jobhunt.db.models import AuditLog


class SafetyError(RuntimeError):
    """Base for all safety blocks."""


class KillSwitchActive(SafetyError):
    pass


class OutsideWorkingHours(SafetyError):
    pass


class DailyCapExceeded(SafetyError):
    pass


def _parse_hhmm(value: str) -> time:
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


def within_working_hours(now_local: datetime, start: str, end: str) -> bool:
    """Pure check: is the local time inside [start, end]? Handles overnight windows."""
    t = now_local.timetz().replace(tzinfo=None)
    s, e = _parse_hhmm(start), _parse_hhmm(end)
    if s <= e:
        return s <= t <= e
    # Overnight window (e.g. 22:00–06:00)
    return t >= s or t <= e


class SafetyManager:
    def __init__(self, config: SafetyConfig):
        self.config = config
        self._caps = {
            ACTION_SCRAPE: config.caps.scrapes_per_day,
            ACTION_DETAIL_FETCH: config.caps.detail_views_per_day,
            ACTION_EASY_APPLY: config.caps.easy_apply_launches_per_day,
        }

    # ── delays ───────────────────────────────────────────────────────────────
    def next_delay_seconds(self) -> float:
        p = self.config.pacing
        return random.uniform(p.min_action_delay_sec, p.max_action_delay_sec)

    # ── working hours ──────────────────────────────────────────────────────
    def _now_local(self) -> datetime:
        tz = ZoneInfo(self.config.pacing.working_hours.tz)
        return datetime.now(tz)

    def is_within_working_hours(self) -> bool:
        wh = self.config.pacing.working_hours
        if not wh.enabled:
            return True
        return within_working_hours(self._now_local(), wh.start, wh.end)

    # ── daily caps ─────────────────────────────────────────────────────────
    def _count_today(self, session: Session, action: str) -> int:
        wh = self.config.pacing.working_hours
        tz = ZoneInfo(wh.tz)
        local_midnight = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
        day_start_utc = local_midnight.astimezone(UTC)
        stmt = (
            select(func.count())
            .select_from(AuditLog)
            .where(AuditLog.action == action, AuditLog.created_at >= day_start_utc)
        )
        return int(session.execute(stmt).scalar_one())

    def remaining(self, session: Session, action: str) -> int | None:
        cap = self._caps.get(action)
        if cap is None:
            return None
        return max(0, cap - self._count_today(session, action))

    # ── the gate ─────────────────────────────────────────────────────────────
    def ensure_can(self, session: Session, action: str) -> None:
        """Raise a SafetyError if `action` is not currently permitted."""
        if self.config.kill_switch:
            raise KillSwitchActive("kill switch is active; all automation blocked")
        if not self.is_within_working_hours():
            raise OutsideWorkingHours("outside configured working hours")
        cap = self._caps.get(action)
        if cap is not None and self._count_today(session, action) >= cap:
            raise DailyCapExceeded(f"daily cap reached for {action} ({cap})")


def cooldown_until(error: bool, config: SafetyConfig, base: datetime | None = None) -> datetime:
    """When the next run may start, given post-run / post-error cooldowns."""
    base = base or datetime.now(UTC)
    minutes = (
        config.pacing.post_error_cooldown_min if error else config.pacing.post_run_cooldown_min
    )
    return base + timedelta(minutes=minutes)
