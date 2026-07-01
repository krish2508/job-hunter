# JobHunt — AI-Powered Job Search Automation

A **single-user, locally-run** application that fetches LinkedIn jobs, scores them against your
resume with an LLM, and helps you apply — while keeping **you in control of every submission**.

> ⚠️ This tool automates parts of LinkedIn. Read [`docs/SAFETY.md`](docs/SAFETY.md) before running
> anything. The design deliberately keeps job submissions human-gated to protect your account.

---

## What it does (Version 1)

1. **Fetch** LinkedIn jobs (Playwright scraper using your logged-in session).
2. **Store** every job in PostgreSQL with the raw payload preserved.
3. **De-duplicate** jobs across runs.
4. **Parse** the job description into structured fields.
5. **Score** each job against your resume with an LLM (rubric → sub-scores → bucket + rationale).
6. **Categorize** into **Excellent Match · Good Match · Review · Skip**.
7. **Display** everything in a web dashboard (search, filter, sort, full rationale).
8. **Apply**:
   - **Easy Apply** jobs → one click launches a Playwright browser to the application; **you review and press Submit**.
   - **Non-Easy-Apply** jobs → a button opens the LinkedIn job page; **you apply manually**.
9. **Track** application status through the dashboard.

### Explicitly out of scope for V1
No auto-submit, no recruiter outreach, no connection requests, no cover-letter/resume tailoring,
and **no job sources other than LinkedIn**. These are designed-for but not built — see
[`docs/ROADMAP.md`](docs/ROADMAP.md).

---

## Tech stack

| Concern | Choice |
|---|---|
| Backend / API | **FastAPI** (Python 3.12+) |
| Database | **PostgreSQL** |
| Frontend | **HTMX + Jinja2 + Tailwind CSS** (server-rendered, no SPA build) |
| Browser automation | **Playwright** (headful, your real session) |
| Background work | **PostgreSQL-backed task queue** (`SKIP LOCKED`) + **APScheduler** |
| LLM | **Gemini Flash + Claude Haiku + Claude Sonnet**, routed per task |
| Packaging | **uv** |
| Migrations | **Alembic** |
| Containers | **Docker** (Postgres in V1; app optional) |
| Tests | **pytest** |

Rationale for each choice lives in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Documentation

| Doc | Purpose |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components, interfaces, state machine, data flow, directory layout |
| [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) | PostgreSQL schema, enums, relationships, dedup keys |
| [`docs/SCRAPER.md`](docs/SCRAPER.md) | LinkedIn scraping & Playwright architecture in depth |
| [`docs/LLM_ROUTING.md`](docs/LLM_ROUTING.md) | Which model runs which task and why |
| [`docs/CONFIG.md`](docs/CONFIG.md) | Every configurable knob (`config.yaml` + `.env`) |
| [`docs/SAFETY.md`](docs/SAFETY.md) | Rate limits, kill switch, dry-run, audit, ToS/PII |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phased delivery plan with acceptance criteria |

---

## Status

**Phase 1 — documentation & design.** No application code yet. The build order is in
[`docs/ROADMAP.md`](docs/ROADMAP.md):

1. Setup, schema, config, architecture *(docs first — you are here)*
2. LinkedIn scraper + storage + dedup
3. LLM scoring pipeline + dashboard
4. Easy Apply assisted workflow (human approval before submit)
5. Resume parsing, versions, application tracking, analytics

---

## Quickstart (planned — not yet implemented)

```bash
uv sync                       # install deps
docker compose up -d db       # start PostgreSQL
uv run alembic upgrade head   # create schema
uv run playwright install chromium
cp .env.example .env          # add API keys
cp config/config.example.yaml config/config.yaml   # set your filters
uv run jobhunt login          # one-time LinkedIn login, saves session
uv run uvicorn jobhunt.main:app --reload           # dashboard at http://localhost:8000
```
