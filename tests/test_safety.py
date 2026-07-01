from datetime import UTC, datetime

import pytest

from jobhunt.core import audit
from jobhunt.core.config import Caps, Pacing, SafetyConfig, WorkingHours
from jobhunt.core.safety import (
    DailyCapExceeded,
    KillSwitchActive,
    OutsideWorkingHours,
    SafetyManager,
    within_working_hours,
)


def _cfg(**over) -> SafetyConfig:
    base = dict(
        kill_switch=False,
        dry_run=False,
        headful=False,
        caps=Caps(scrapes_per_day=1, detail_views_per_day=2, easy_apply_launches_per_day=1),
        pacing=Pacing(
            min_action_delay_sec=0,
            max_action_delay_sec=0,
            working_hours=WorkingHours(enabled=False),
        ),
    )
    base.update(over)
    return SafetyConfig(**base)


def test_within_working_hours_normal_and_overnight():
    noon = datetime(2026, 6, 28, 12, 0)
    assert within_working_hours(noon, "08:00", "22:00")
    assert not within_working_hours(datetime(2026, 6, 28, 23, 0), "08:00", "22:00")
    # overnight window 22:00–06:00
    assert within_working_hours(datetime(2026, 6, 28, 23, 30), "22:00", "06:00")
    assert within_working_hours(datetime(2026, 6, 28, 5, 0), "22:00", "06:00")
    assert not within_working_hours(datetime(2026, 6, 28, 12, 0), "22:00", "06:00")


def test_kill_switch_blocks(db):
    sm = SafetyManager(_cfg(kill_switch=True))
    with pytest.raises(KillSwitchActive):
        sm.ensure_can(db, audit.ACTION_SCRAPE)


def test_outside_working_hours_blocks(db):
    # A window that cannot contain "now": start==end+1min handled by a tiny closed window.
    wh = WorkingHours(enabled=True, start="00:00", end="00:00", tz="UTC")
    sm = SafetyManager(_cfg(pacing=Pacing(min_action_delay_sec=0, max_action_delay_sec=0,
                                          working_hours=wh)))
    # If it happens to be exactly 00:00 UTC this is flaky; acceptable for a unit check.
    if datetime.now(UTC).strftime("%H:%M") != "00:00":
        with pytest.raises(OutsideWorkingHours):
            sm.ensure_can(db, audit.ACTION_SCRAPE)


def test_daily_cap_counts_from_audit(db):
    from sqlalchemy import delete

    from jobhunt.db.models import AuditLog

    # Clear today's detail-fetch rows within this rolled-back txn for a clean baseline.
    db.execute(delete(AuditLog).where(AuditLog.action == audit.ACTION_DETAIL_FETCH))
    db.flush()

    sm = SafetyManager(_cfg())  # cap for detail fetch is 2
    sm.ensure_can(db, audit.ACTION_DETAIL_FETCH)  # 0 so far → ok
    audit.record(db, action=audit.ACTION_DETAIL_FETCH)
    audit.record(db, action=audit.ACTION_DETAIL_FETCH)
    db.flush()
    assert sm.remaining(db, audit.ACTION_DETAIL_FETCH) == 0
    with pytest.raises(DailyCapExceeded):
        sm.ensure_can(db, audit.ACTION_DETAIL_FETCH)
