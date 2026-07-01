# Scraper (LinkedIn, Playwright)

V1 scrapes **LinkedIn only**, using **Playwright** driving your **real, logged-in session**. The
same browser layer is reused for Easy Apply (see [`ARCHITECTURE.md`](ARCHITECTURE.md) §6).

> This automates LinkedIn, which is against its Terms of Service and risks account restriction.
> Read [`SAFETY.md`](SAFETY.md). Every default here is tuned for *low and slow*, not throughput.

The implementation lives behind the `JobSource` interface so other sources can be added later
without touching storage/scoring/dashboard.

---

## 1. Login & session handling

- **One-time interactive login.** A `jobhunt login` command launches a **headful** Chromium, you log
  in by hand (including any 2FA/checkpoint), then we persist the authenticated session. No
  credentials are ever stored by the app or sent to an LLM.
- **Reuse, don't re-login.** Subsequent runs load the saved session. We avoid programmatic
  username/password login entirely — it is the single biggest trigger for security checkpoints.
- **Session validation.** Before each run, open the feed/jobs page and check for an authenticated
  marker. If we detect a logout/checkpoint/redirect to login, we **stop** and surface "re-login
  required" in the dashboard rather than attempting to log in automatically.

## 2. Cookie / storage strategy

- Use a **persistent browser context** via a dedicated `user_data_dir` (a real Chromium profile),
  **or** Playwright `storage_state` JSON — default to `user_data_dir` because it keeps the full
  fingerprint (cookies, local storage, service workers) consistent across runs, which looks more
  like a normal user than re-injecting cookies.
- Location: a git-ignored path under the project (e.g. `./.session/linkedin/`). Treated as a secret.
- One profile = one identity. We never run multiple concurrent contexts on the same account.

## 3. Search URL generation

- Build LinkedIn jobs search URLs from `SearchParams` (keywords, location, remote filter, date
  posted, experience level, etc.) defined in `config.yaml` (see [`CONFIG.md`](CONFIG.md)).
- Prefer URL **query parameters** (the `f_*` filter params, `keywords`, `location`, `geoId`,
  `f_TPR` for date) over clicking UI filters — fewer interactions, less detectable, deterministic.
- Each distinct `SearchParams` set is one logical search; multiple saved searches can be configured.

## 4. Pagination & 5. Infinite scrolling

LinkedIn's job list uses a mix of pagination and lazy-loaded scrolling:

- **Scroll** the results pane incrementally with **randomized pauses** and **human-like step sizes**
  to trigger lazy loading; wait for network-idle / new card count to settle between steps.
- Advance through pages via the pagination control (or `start=` offset) until one of the **stop
  conditions**: configured max pages/jobs reached, no new cards after N scrolls, or we hit jobs we've
  already seen this run.
- Hard caps from `config.yaml` bound total cards per run regardless of how many exist.

## 6. Job card extraction

- From each result card, extract the cheap list-level fields: `external_id`, `url`, `title`,
  `company`, `location`, and the `easy_apply` badge when present on the card.
- Cards are the dedup gate: compute the fingerprint and **skip detail fetch for jobs already stored**
  (just bump `last_seen_at`) — this massively reduces page loads on repeat runs.

## 7. Job detail extraction

- For **new** jobs only, open the detail view to capture: full `description_raw`/`description_text`,
  `remote_type`, `employment_type`, `seniority`, salary if shown, `posted_at`, and the
  authoritative **Easy Apply vs external apply** signal (with `apply_url` if external).
- Detail visits are rate-limited and paced (see [`SAFETY.md`](SAFETY.md)).
- The full scraped object is stored verbatim in `jobs.raw_payload` so parsing can be redone offline.

## 8. Easy Apply detection

- Authoritative signal comes from the **detail view apply button**: an "Easy Apply" button → in-app
  flow; a generic "Apply" → external (`apply_url` captured).
- Card-level badge is used as a hint/pre-filter only; the detail-view button is the source of truth
  written to `jobs.easy_apply`.
- This boolean drives the dashboard: Easy Apply → assisted Playwright apply; otherwise → "Open on
  LinkedIn" for manual application.

## 9. Anti-duplication strategy

- Aligns with [`DATA_MODEL.md`](DATA_MODEL.md): primary dedup on `(source, external_id)`, fallback
  fingerprint hash of normalized `company|title|location`.
- **Two layers:** in-run (a `seen` set to stop early and skip detail fetches) and cross-run (DB
  upsert on fingerprint). Re-seen jobs only bump `last_seen_at`; scores and application state are
  never reset.

## 10. Playwright architecture

- **Async Playwright**, single shared browser context, **one page operation at a time** (no parallel
  tabs against LinkedIn).
- Encapsulated in `sources/linkedin/`:
  - `session.py` — context creation, login state load/validate.
  - `search.py` — URL build, pagination, scrolling, stop conditions.
  - `extract.py` — card + detail parsing, Easy Apply detection.
  - `selectors.py` — **all** CSS/XPath selectors centralized here (see §13).
- Runs inside the worker. Headful for `login` and Easy Apply; scraping can be headful or headless
  (headful is safer-looking; configurable).
- The same context is handed to `LinkedInEasyApplyProvider` so apply reuses the live session.

## 11. Error handling

- **Classify failures:** transient (timeout, network, element-not-ready) vs structural (selector
  missing → layout changed) vs **account** (checkpoint/login wall/rate-limit page).
- Transient → retry with backoff (§12). Structural → fail the run, log which selector broke, alert in
  dashboard (don't hammer). **Account → stop immediately**, set "re-login/cooldown required", never
  retry into a checkpoint.
- Every run writes a `scrape_runs` row with status, counts, and error; every navigation/extraction
  milestone writes to `audit_log`.
- Screenshots/HTML dumps captured on failure (git-ignored) to debug selector breakage.

## 12. Retry strategy

- Task-level retries via the `task_queue` (`attempts`/`max_attempts`, exponential backoff in
  `scheduled_at`).
- In-page retries are small and bounded (e.g. re-wait for a selector a few times) — we do **not**
  aggressively retry actions that could look like bot behavior.
- A global **kill switch** and **daily caps** (SAFETY.md) override all retries.

## 13. Selector strategy

- All selectors in **one module** (`selectors.py`) so LinkedIn UI changes are a one-file fix.
- Prefer **stable, semantic** anchors: ARIA roles, `data-*`/`aria-label` attributes, visible text via
  Playwright `get_by_role`/`get_by_text`, over brittle deep CSS/class chains (LinkedIn classes are
  obfuscated and rotate).
- Each logical element has a **primary + fallback** selector. Missing selector raises a typed
  `SelectorError` naming the element, so failures point straight at what to fix.
- Selectors are versioned/dated in comments to track LinkedIn layout drift.

## 14. Future provider interface

```python
class JobSource(Protocol):
    name: str
    def search(self, params: SearchParams) -> Iterator[RawJob]: ...
```
- `SearchParams` and `RawJob` are source-agnostic dataclasses; LinkedIn-specifics stay inside
  `sources/linkedin/`.
- Adding Indeed/others = implement `JobSource`, map their fields to `RawJob`, register the source.
  Storage, dedup, scoring, and dashboard are untouched.
- Apify (mentioned early on) can be added later as just another `JobSource` implementation if you
  prefer hosted scraping over local Playwright for some source — the rest of the system doesn't care.
