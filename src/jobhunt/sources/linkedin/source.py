"""LinkedInSource — the V1 JobSource implementation (docs/SCRAPER.md §10).

Orchestrates: authenticated persistent context → paginated search → incremental scroll →
card extraction → detail fetch for *new* cards only (cap-gated, human-paced) → RawJob.

Already-stored jobs are yielded card-only (no detail fetch) so ingest just bumps `last_seen_at`,
which massively reduces page loads on repeat runs (§6).
"""

from __future__ import annotations

import time

from playwright.sync_api import Page, sync_playwright
from sqlalchemy import select
from sqlalchemy.orm import Session

from jobhunt.core import audit
from jobhunt.core.logging import get_logger
from jobhunt.core.safety import DailyCapExceeded, SafetyManager
from jobhunt.db.models import Job
from jobhunt.pipeline.dedup import fingerprint
from jobhunt.sources.base import RawJob, SearchParams
from jobhunt.sources.linkedin import session as ls
from jobhunt.sources.linkedin.extract import job_id_from_url, parse_cards, parse_detail
from jobhunt.sources.linkedin.search import build_search_url

log = get_logger("jobhunt.linkedin.source")

_PAGE_SIZE = 25


class LinkedInSource:
    name = "linkedin"

    def __init__(self, db: Session, safety: SafetyManager, *, headful: bool = True):
        self.db = db
        self.safety = safety
        self.headful = headful

    def _sleep(self) -> None:
        time.sleep(self.safety.next_delay_seconds())

    def _known_fingerprints(self) -> set[str]:
        rows = self.db.execute(select(Job.fingerprint).where(Job.source == self.name)).scalars()
        return set(rows)

    def _scroll_results(self, page: Page, steps: int = 6) -> None:
        """Incrementally scroll the results pane to trigger lazy loading (§5)."""
        for _ in range(steps):
            page.mouse.wheel(0, 1800)
            time.sleep(min(1.0, self.safety.next_delay_seconds() / 4))

    def _fetch_detail(self, page: Page, card: dict) -> dict:
        url = card.get("url")
        if url:
            page.goto(url, wait_until="domcontentloaded")
        self._sleep()
        detail = parse_detail(page)
        audit.record(
            self.db,
            action=audit.ACTION_DETAIL_FETCH,
            target_type="job_url",
            target_id=card.get("external_id") or (url or "")[:64],
        )
        self.db.commit()  # persist so the daily-cap counter sees this fetch
        return detail

    def search(self, params: SearchParams):  # -> Iterator[RawJob]
        known = self._known_fingerprints()
        with sync_playwright() as p:
            context = ls.launch_context(p, headful=self.headful, account="scrape")
            try:
                if not ls.is_authenticated(context):
                    raise RuntimeError(
                        "LinkedIn scrape session is not authenticated — "
                        "run `jobhunt login --account scrape` first."
                    )
                page = context.pages[0] if context.pages else context.new_page()
                yielded = 0
                for page_index in range(params.max_pages):
                    url = build_search_url(params, start=page_index * _PAGE_SIZE)
                    page.goto(url, wait_until="domcontentloaded")
                    self._sleep()
                    self._scroll_results(page)

                    cards = parse_cards(page)
                    if not cards:
                        break

                    for card in cards:
                        if yielded >= params.max_jobs:
                            return
                        ext = card.get("external_id") or job_id_from_url(card.get("url"))
                        fp = fingerprint(
                            self.name, ext, card.get("title"), card.get("company"),
                            card.get("location"),
                        )
                        if fp in known:
                            # Seen before: yield card-only so ingest bumps last_seen_at, no detail.
                            yield self._raw_from_card(card, ext)
                            yielded += 1
                            continue
                        try:
                            self.safety.ensure_can(self.db, audit.ACTION_DETAIL_FETCH)
                        except DailyCapExceeded:
                            log.warning("Detail-fetch daily cap reached; ending scrape early.")
                            return
                        detail = self._fetch_detail(page, card)
                        known.add(fp)
                        yield self._raw_from_detail(card, ext, detail)
                        yielded += 1
            finally:
                context.close()

    def _raw_from_card(self, card: dict, ext: str | None) -> RawJob:
        return RawJob(
            source=self.name,
            external_id=ext,
            url=card.get("url") or "",
            title=card.get("title") or "",
            company=card.get("company") or "",
            location=card.get("location"),
            easy_apply=bool(card.get("easy_apply_hint")),
            raw_payload={"card": card},
        )

    def _raw_from_detail(self, card: dict, ext: str | None, detail: dict) -> RawJob:
        return RawJob(
            source=self.name,
            external_id=ext,
            url=card.get("url") or "",
            title=detail.get("title") or card.get("title") or "",
            company=detail.get("company") or card.get("company") or "",
            location=detail.get("location") or card.get("location"),
            easy_apply=bool(detail.get("easy_apply")),
            apply_url=detail.get("apply_url"),
            description_raw=detail.get("description_raw"),
            raw_payload={"card": card, "detail": detail},
        )
