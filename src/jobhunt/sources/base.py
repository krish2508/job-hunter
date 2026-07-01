"""JobSource interface — the seam for adding job providers (LinkedIn now, others later).

V1 ships exactly one implementation (LinkedIn). Adding a source means implementing this
Protocol and mapping the provider's fields onto `RawJob`; storage, dedup, scoring, and the
dashboard are untouched. See docs/ARCHITECTURE.md §3 and docs/SCRAPER.md §14.

This is an interface stub — implementations land in Phase 2.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(slots=True)
class SearchParams:
    """Source-agnostic search description (built from config.yaml `searches`)."""

    keywords: str
    location: str | None = None
    remote: list[str] = field(default_factory=list)
    date_posted: str = "any"
    experience_levels: list[str] = field(default_factory=list)
    max_pages: int = 5
    max_jobs: int = 100


@dataclass(slots=True)
class RawJob:
    """Normalized scrape output, before dedup/parsing/scoring."""

    source: str
    external_id: str | None
    url: str
    title: str
    company: str
    location: str | None = None
    easy_apply: bool = False
    apply_url: str | None = None
    description_raw: str | None = None
    raw_payload: dict | None = None


@runtime_checkable
class JobSource(Protocol):
    name: str

    def search(self, params: SearchParams) -> Iterator[RawJob]:
        """Yield jobs matching params. Implementations must respect safety caps/pacing."""
        ...
