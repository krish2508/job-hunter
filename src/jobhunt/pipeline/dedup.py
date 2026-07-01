"""Deduplication primitives.

A job's identity is a `fingerprint` (see docs/DATA_MODEL.md):
  - if a stable source id (`external_id`) exists, the fingerprint is derived from it (1:1 with
    the posting), so the two unique constraints in the schema never disagree;
  - otherwise it falls back to a content hash of normalized company|title|location, which collapses
    re-postings of the same role.

These functions are pure and fully unit-tested.
"""

from __future__ import annotations

import hashlib
import re

_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"[^\w\s]")
# Seniority / noise tokens stripped from titles before content-hashing.
_NOISE = re.compile(
    r"\b(senior|sr|junior|jr|staff|principal|lead|i{1,3}|iv|v|remote|hybrid|onsite)\b"
)


def normalize(value: str | None) -> str:
    """Lowercase, strip punctuation and seniority noise, collapse whitespace."""
    if not value:
        return ""
    text = value.casefold()
    text = _PUNCT.sub(" ", text)
    text = _NOISE.sub(" ", text)
    return _WS.sub(" ", text).strip()


def fingerprint(
    source: str,
    external_id: str | None,
    title: str | None,
    company: str | None,
    location: str | None,
) -> str:
    """Stable 64-char hex identity for a job within a source."""
    if external_id:
        key = f"{source}|id|{external_id.strip()}"
    else:
        key = f"{source}|c|{normalize(company)}|{normalize(title)}|{normalize(location)}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()
