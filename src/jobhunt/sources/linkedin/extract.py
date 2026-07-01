"""Extraction helpers (docs/SCRAPER.md §6–8).

Parse search-result cards and the job detail pane into plain dicts. Kept separate from the
orchestration in `source.py` so selector changes stay localized and the pure helpers
(`job_id_from_url`) are unit-testable.
"""

from __future__ import annotations

import re

from playwright.sync_api import Page

from jobhunt.sources.linkedin import selectors as S

_JOB_ID_RE = re.compile(r"/jobs/view/(\d+)")
_CURRENTJOBID_RE = re.compile(r"currentJobId=(\d+)")


def job_id_from_url(url: str | None) -> str | None:
    """Extract the stable LinkedIn job id from a job URL. Pure + tested."""
    if not url:
        return None
    for rx in (_JOB_ID_RE, _CURRENTJOBID_RE):
        m = rx.search(url)
        if m:
            return m.group(1)
    return None


def _text(locator) -> str | None:
    try:
        if locator.count() == 0:
            return None
        return (locator.first.inner_text() or "").strip() or None
    except Exception:  # noqa: BLE001 - missing element is expected, not fatal
        return None


def parse_cards(page: Page) -> list[dict]:
    """Return one dict per visible result card: external_id, url, title, company, location."""
    cards: list[dict] = []
    handles = page.locator(S.RESULT_CARD)
    for i in range(handles.count()):
        card = handles.nth(i)
        link = card.locator(S.CARD_LINK).first
        href = link.get_attribute("href") if link.count() else None
        url = f"https://www.linkedin.com{href}" if href and href.startswith("/") else href
        external_id = job_id_from_url(url) or (
            card.get_attribute("data-job-id") or card.get_attribute("data-occludable-job-id")
        )
        cards.append(
            {
                "external_id": external_id,
                "url": url,
                "title": _text(link) or _text(card.locator(S.CARD_LINK)),
                "company": _text(card.locator(S.CARD_COMPANY)),
                "location": _text(card.locator(S.CARD_LOCATION)),
                "easy_apply_hint": card.locator(S.CARD_EASY_APPLY_HINT).count() > 0,
            }
        )
    return cards


def parse_detail(page: Page) -> dict:
    """Parse the open job detail pane. Easy-Apply button is the authoritative signal (§8)."""
    easy_apply = page.locator(S.DETAIL_EASY_APPLY_BUTTON).count() > 0
    apply_url = None
    if not easy_apply:
        btn = page.locator(S.DETAIL_APPLY_BUTTON).first
        if btn.count():
            apply_url = btn.get_attribute("href")
    return {
        "title": _text(page.locator(S.DETAIL_TITLE)),
        "company": _text(page.locator(S.DETAIL_COMPANY)),
        "location": _text(page.locator(S.DETAIL_LOCATION)),
        "description_raw": _text(page.locator(S.DETAIL_DESCRIPTION)),
        "easy_apply": easy_apply,
        "apply_url": apply_url,
    }
