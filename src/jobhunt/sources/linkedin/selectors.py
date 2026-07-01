"""All LinkedIn selectors in one place (docs/SCRAPER.md §13).

LinkedIn's class names are obfuscated and rotate, so we prefer stable anchors (roles, aria,
hrefs, data-* attributes) and keep a primary + fallback per element. When LinkedIn changes its
layout, this is the only file that should need editing. Selectors are dated for drift tracking.

Last reviewed: 2026-06 (best-effort; verify against the live site).
"""

from __future__ import annotations

# Search results list
RESULTS_CONTAINER = "div.jobs-search-results-list, div.scaffold-layout__list"
RESULT_CARD = "li.jobs-search-results__list-item, div.job-card-container"
CARD_LINK = "a.job-card-list__title, a.job-card-container__link"
CARD_COMPANY = "span.job-card-container__primary-description, div.artdeco-entity-lockup__subtitle"
CARD_LOCATION = "li.job-card-container__metadata-item, div.artdeco-entity-lockup__caption"
CARD_EASY_APPLY_HINT = "li.job-card-container__footer-item:has-text('Easy Apply')"

# Pagination
PAGINATION = "div.jobs-search-pagination, ul.artdeco-pagination__pages"

# Job detail pane
DETAIL_TITLE = "h1.job-title, h1.t-24"
DETAIL_COMPANY = "div.job-details-jobs-unified-top-card__company-name a, a.topcard__org-name-link"
DETAIL_LOCATION = "div.job-details-jobs-unified-top-card__primary-description-container"
DETAIL_DESCRIPTION = "div.jobs-description__content, div.jobs-box__html-content"
# The authoritative Easy-Apply signal: the apply button in the detail pane.
DETAIL_EASY_APPLY_BUTTON = "button.jobs-apply-button:has-text('Easy Apply')"
DETAIL_APPLY_BUTTON = "button.jobs-apply-button, a.jobs-apply-button"

# Auth markers
NAV_AUTHENTICATED = "header.global-nav, div.feed-identity-module"
