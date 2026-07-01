"""LinkedIn jobs search-URL construction.

We drive search via URL query parameters (the `f_*` filters) rather than clicking UI controls —
fewer interactions, deterministic, less detectable (see docs/SCRAPER.md §3). Pure + unit-tested.
"""

from __future__ import annotations

from urllib.parse import urlencode

from jobhunt.sources.base import SearchParams

_JOBS_SEARCH = "https://www.linkedin.com/jobs/search/"

# LinkedIn workplace-type codes for f_WT
_REMOTE_CODE = {"onsite": "1", "remote": "2", "hybrid": "3"}

# Experience-level codes for f_E
_EXPERIENCE_CODE = {
    "internship": "1",
    "entry": "2",
    "associate": "3",
    "mid": "4",
    "senior": "5",
    "director": "6",
}

# Date-posted → f_TPR seconds window
_DATE_POSTED_SECONDS = {
    "past_24h": "r86400",
    "past_week": "r604800",
    "past_month": "r2592000",
}


def build_search_url(params: SearchParams, *, start: int = 0) -> str:
    """Build a LinkedIn jobs search URL for the given params and pagination offset."""
    query: dict[str, str] = {"keywords": params.keywords}
    if params.location:
        query["location"] = params.location

    wt = [_REMOTE_CODE[r] for r in params.remote if r in _REMOTE_CODE]
    if wt:
        query["f_WT"] = ",".join(wt)

    exp = [_EXPERIENCE_CODE[e] for e in params.experience_levels if e in _EXPERIENCE_CODE]
    if exp:
        query["f_E"] = ",".join(exp)

    tpr = _DATE_POSTED_SECONDS.get(params.date_posted)
    if tpr:
        query["f_TPR"] = tpr

    if start:
        query["start"] = str(start)

    return f"{_JOBS_SEARCH}?{urlencode(query)}"
