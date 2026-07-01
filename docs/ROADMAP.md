# Roadmap

Build order is chosen so you get **useful, low-risk value first**: the scoring/dashboard pipeline is
valuable even with zero browser automation, and it can't get your account banned. The risky browser
write-path comes only after the safe core is solid.

Each phase lists deliverables and **acceptance criteria** (done = criteria met + tests pass).

---

## Phase 1 — Setup, schema, config, architecture  ✅ *docs complete*

**Deliverables**
- This documentation set.
- `uv` project (`pyproject.toml`), `.env.example`, `config.example.yaml`.
- `docker-compose.yml` for PostgreSQL.
- SQLAlchemy models + initial Alembic migration for all V1 tables ([`DATA_MODEL.md`](DATA_MODEL.md)).
- App skeleton (FastAPI factory, config loader, logging, empty interface modules per
  [`ARCHITECTURE.md`](ARCHITECTURE.md)).

**Acceptance**
- `uv run alembic upgrade head` creates the full schema on a fresh DB.
- App starts; `/health` returns OK; config + `.env` load and validate.

---

## Phase 2 — LinkedIn scraper + storage + dedup

**Deliverables**
- `JobSource` interface + `LinkedInSource` (Playwright): session handling, search URL build,
  pagination, scrolling, card + detail extraction, Easy Apply detection ([`SCRAPER.md`](SCRAPER.md)).
- `jobhunt login` one-time interactive login.
- Ingest service: fingerprint dedup, upsert, `scrape_runs` + `audit_log`.
- PostgreSQL task queue + APScheduler; `scrape` task handler.
- `core/safety.py` enforcing caps/pacing/kill-switch/dry-run.

**Acceptance**
- A scrape run stores jobs with correct `easy_apply` flags and raw payloads.
- Re-running the same search creates **no duplicates** (only `last_seen_at` bumps).
- Safety caps and dry-run are honored; every action is in `audit_log`.

---

## Phase 3 — LLM scoring pipeline + dashboard

**Deliverables**
- `llm/` provider abstraction + router (Gemini/Claude) per [`LLM_ROUTING.md`](LLM_ROUTING.md).
- `pipeline/`: hard filters → field extraction → two-stage rubric scoring; `score` task handler.
- `job_scores` written with sub-scores, bucket, rationale, model/prompt version.
- Dashboard (HTMX + Jinja + Tailwind): jobs list with **search / filter / sort**, bucket badges,
  job detail with full rationale, scrape-run/activity log views.

**Acceptance**
- Every new job gets a latest score and a bucket; dealbreakers reject before any scoring call.
- Dashboard lists/filters/sorts jobs and shows the scoring rationale.
- Re-scoring a job preserves history (`is_latest` flips correctly).

---

## Phase 4 — Easy Apply assisted workflow (human approval before submit)

**Deliverables**
- `ApplicationProvider` interface; `LinkedInEasyApplyProvider` (assisted) + `ManualProvider`.
- Dashboard **Apply** action: Easy Apply → launches headful browser, opens application, (best-effort)
  pre-fills known fields + drafts screening answers via Sonnet; **human reviews and submits**.
- Non-Easy-Apply → "Open on LinkedIn" + "Mark applied (manual)".
- `applications` + `application_events` lifecycle; `screening_answers` storage.

**Acceptance**
- Clicking Apply on an Easy Apply job opens the live application pre-filled; the app **never**
  auto-submits; on your submit the application flips to `applied` with `submitted_at`.
- Manual jobs create an `application(apply_method=manual)` and track status.
- All apply actions are rate-limited, kill-switch-aware, and audited.

---

## Phase 5 — Resume parsing, versions, application tracking, analytics

**Deliverables**
- Resume upload + parsing (Sonnet) into structured `resumes.parsed`; multiple versions, one master.
- Rescore-on-resume-change.
- Full application tracker UI (status transitions, notes, history).
- Analytics: jobs/day, bucket distribution, applies, response/interview funnel, scrape health.

**Acceptance**
- Multiple resume versions exist; scoring uses the selected resume; changing it can trigger rescore.
- Application tracker reflects lifecycle accurately; analytics render from real data.

---

## Beyond V1 (designed-for, not built)

These slot into existing interfaces without schema/business-logic rewrites:

- **Automatic submission** — a behaviour toggle on `ApplicationProvider` + safety policy, gated
  behind explicit config and the kill switch.
- **Recruiter outreach** — finder + message generation; connection requests/follow-ups through the
  same approval queue and safety caps. New `task_type`s (`outreach`) already reserved.
- **Connection requests & follow-ups** — low-stakes write actions, auto within caps once enabled.
- **Resume tailoring & cover letters** — new LLM tasks in the router.
- **Additional ATS providers** (Greenhouse, Lever, Ashby, Workday) — new `ApplicationProvider`s.
- **Additional job sources** (incl. Apify-hosted scraping) — new `JobSource`s.
