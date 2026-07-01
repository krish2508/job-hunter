# Architecture

Single-user, local-first. The guiding principle is **simplicity now, seams for later** — we add
just enough abstraction (a handful of interfaces) so the future roadmap items slot in without a
rewrite, and nothing more.

---

## 1. High-level shape

```
                         ┌──────────────────────────────────────────────┐
                         │                FastAPI process                │
                         │                                               │
   Browser (you) ──────► │  Web layer (HTMX + Jinja2 + Tailwind)         │
   localhost:8000        │     routes → services → DB                    │
                         │                                               │
                         │  APScheduler ── enqueues ──► task_queue (PG)  │
                         │                                               │
                         │  Worker loop ── claims tasks (SKIP LOCKED) ──►│
                         │     ├─ ScrapeJob    → LinkedIn JobSource ─────┼──► Playwright (headful)
                         │     ├─ ScoreJob     → LLM Router ─────────────┼──► Gemini / Claude
                         │     └─ (future) ApplyPrep, Outreach…          │
                         └───────────────────────┬───────────────────────┘
                                                 │
                                                 ▼
                                        PostgreSQL (source of truth)
```

In V1 the API, scheduler, and worker run in **one process** for simplicity. The worker is just an
async loop polling the `task_queue` table. If we ever need scale, the worker can be split into its
own process with zero schema changes (the queue is already in Postgres).

The Easy Apply flow is the one place automation drives a **visible, headful** browser the user
interacts with — see §6.

---

## 2. Layers

```
web/        HTTP + HTMX endpoints, Jinja templates, Tailwind. Thin — delegates to services.
services/   Business logic: ingest, dedup, scoring orchestration, application tracking.
pipeline/   Pure-ish steps: dedup, hard filters, scoring. Composed by services.
sources/    JobSource interface + LinkedIn implementation (Playwright scraper).
apply/      ApplicationProvider interface + LinkedIn Easy Apply implementation.
llm/        Provider abstraction + per-task router (Gemini/Claude).
tasks/      PostgreSQL-backed queue + APScheduler wiring.
core/       Cross-cutting: config, safety (rate limits/kill switch), logging, audit.
db/         SQLAlchemy models, session, Alembic migrations.
```

Dependency rule: `web → services → {pipeline, sources, apply, llm} → core/db`. Lower layers never
import upper layers.

---

## 3. Extension seams (interfaces)

These are the only abstractions V1 introduces, each justified by a concrete roadmap item.

### `JobSource` — *why: add Indeed/others later*
```
class JobSource(Protocol):
    name: str
    def search(self, params: SearchParams) -> Iterator[RawJob]: ...
```
V1 ships exactly one implementation: `LinkedInSource`. Adding a source = new class + register it;
no changes to storage, dedup, scoring, or dashboard.

### `ApplicationProvider` — *why: add Greenhouse/Lever and auto-submit later*
```
class ApplicationProvider(Protocol):
    name: str
    def can_handle(self, job: Job) -> bool: ...
    def start_application(self, job: Job, ctx: ApplyContext) -> ApplyResult: ...
```
V1 ships `LinkedInEasyApplyProvider` (assisted, human submits) and treats non-Easy-Apply jobs as
the `ManualProvider` (just opens the job URL). Auto-submit is a future provider behaviour toggled
by config, **not** a schema change.

### `LLMProvider` + `Router` — *why: swap models / control cost*
```
class LLMProvider(Protocol):
    def complete(self, req: LLMRequest) -> LLMResponse: ...

class Router:
    def model_for(self, task: LLMTask) -> LLMProvider: ...   # driven by config
```
See [`LLM_ROUTING.md`](LLM_ROUTING.md).

---

## 4. Job lifecycle (state machine)

Two related but distinct states (see [`DATA_MODEL.md`](DATA_MODEL.md) for columns):

**Pipeline status** (`jobs.pipeline_status`) — how far a job got through ingestion:
```
discovered ──► parsed ──► scored
```

**User interest** (`jobs.interest`) — defaults from the score bucket, user can override:
```
undecided ─┬─► shortlisted
           └─► skipped
```

**Application status** (`applications.status`) — created only when you decide to apply:
```
applying ──► applied ──► interviewing ──► offer
   │            │
   ▼            ▼
 failed      rejected / withdrawn
```

A job has **0 or 1** application in V1. Manual and Easy-Apply both create an `application` row; the
difference is recorded in `apply_method`, so business logic and analytics are identical regardless
of how the apply happened — that is what makes "replace manual with automation later" free.

---

## 5. Data flow: fetch → dashboard

1. **Scheduler** (or a manual dashboard trigger) enqueues a `scrape` task with `SearchParams`.
2. **Worker** claims it, runs `LinkedInSource.search()` via Playwright, writes a `scrape_runs` row
   and raw jobs.
3. **Ingest service** computes each job's `fingerprint`, upserts: new jobs inserted, seen jobs get
   `last_seen_at` bumped (dedup, §`DATA_MODEL`).
4. For each **new** job: enqueue a `score` task.
5. **Score task**: apply **hard filters** first (cheap reject on dealbreakers) → if it survives,
   run the **rubric scorer** (LLM) → write a `job_scores` row (`is_latest = true`) and set
   `jobs.pipeline_status = scored`, `interest` defaulted from the bucket.
6. **Dashboard** reads jobs joined to their latest score; user searches/filters/sorts, opens detail,
   reads rationale, and clicks **Apply** or **Open on LinkedIn**.

Every automated step writes to `audit_log`.

---

## 6. Easy Apply flow (V1, human-gated)

```
Dashboard "Apply" button (Easy Apply job)
  → POST /jobs/{id}/apply
  → create application(status=applying, apply_method=easy_apply)
  → LinkedInEasyApplyProvider.start_application():
       launch HEADFUL Chromium on saved session
       navigate to the job, open the Easy Apply modal
       (Phase 4) pre-fill known/simple fields, draft screening answers
  → HUMAN reviews in the real browser window and presses Submit
  → app detects submission (URL/modal change) → application(status=applied, submitted_at=…)
```
The app **never** clicks the final Submit in V1. Non-Easy-Apply jobs skip all of this: the button
is "Open on LinkedIn", and the user marks the job applied manually, which creates an
`application(apply_method=manual)`.

---

## 7. Background work & scheduling

- **Queue:** a `task_queue` table claimed with `SELECT … FOR UPDATE SKIP LOCKED`. No Redis/Celery —
  one fewer service to run locally, and Postgres is already the source of truth. Tasks are
  idempotent and retried with backoff (see [`SAFETY.md`](SAFETY.md)).
- **Scheduler:** **APScheduler** in-process, for periodic scrapes (e.g. nightly) and rescoring.
- **Concurrency:** browser tasks run **one at a time** (a single LinkedIn session, and to stay under
  detection thresholds). LLM tasks may run a small bounded pool.

---

## 8. Frontend (HTMX + Jinja2 + Tailwind)

- Server renders Jinja templates; HTMX swaps fragments for filtering, sorting, pagination, status
  updates, and the Apply action — no SPA, no JS build pipeline.
- Tailwind via the **standalone CLI** (single binary) so there is **no Node dependency**.
- Pages: Jobs list (filter/sort/search), Job detail (rationale + actions), Applications tracker,
  Scrape runs / logs, Settings (read-only view of `config.yaml`).

---

## 9. Configuration & secrets

- **`config/config.yaml`** — behaviour: search params, hard filters, scoring thresholds, model
  routing, safety caps. Human-edited. ([`CONFIG.md`](CONFIG.md))
- **`.env`** — secrets: DB URL, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`. Loaded via
  `pydantic-settings`. Never committed.
- **LinkedIn session** — a Playwright storage-state / user-data-dir on disk, git-ignored.
  ([`SCRAPER.md`](SCRAPER.md))

---

## 10. Proposed directory layout

```
job-hunting/
├── README.md
├── pyproject.toml                 # uv project
├── uv.lock
├── .env.example
├── docker-compose.yml             # postgres (app optional)
├── alembic.ini
├── config/
│   └── config.example.yaml
├── docs/                          # this documentation set
├── migrations/                    # alembic versions
├── src/jobhunt/
│   ├── main.py                    # FastAPI app factory + startup (scheduler, worker)
│   ├── core/
│   │   ├── config.py              # pydantic-settings + yaml loader
│   │   ├── safety.py              # rate limiter, daily caps, kill switch
│   │   ├── audit.py               # audit_log writer
│   │   └── logging.py
│   ├── db/
│   │   ├── base.py
│   │   ├── session.py
│   │   └── models.py
│   ├── sources/
│   │   ├── base.py                # JobSource protocol, SearchParams, RawJob
│   │   └── linkedin/
│   │       ├── source.py
│   │       ├── session.py         # login/storage-state handling
│   │       ├── search.py          # URL build, pagination, scroll
│   │       ├── extract.py         # card + detail parsing, easy-apply detection
│   │       └── selectors.py       # all CSS/XPath in one place
│   ├── apply/
│   │   ├── base.py                # ApplicationProvider protocol
│   │   ├── linkedin_easy_apply.py
│   │   └── manual.py
│   ├── llm/
│   │   ├── base.py                # LLMProvider protocol, LLMTask enum
│   │   ├── router.py
│   │   ├── prompts/               # versioned prompt templates
│   │   └── providers/
│   │       ├── claude.py
│   │       └── gemini.py
│   ├── pipeline/
│   │   ├── dedup.py
│   │   ├── filters.py             # hard dealbreaker filters
│   │   └── scoring.py             # rubric orchestration
│   ├── services/
│   │   ├── ingest.py
│   │   ├── scoring.py
│   │   └── applications.py
│   ├── tasks/
│   │   ├── queue.py               # SKIP LOCKED claim/complete/retry
│   │   ├── scheduler.py           # APScheduler jobs
│   │   └── handlers.py            # scrape/score task handlers
│   └── web/
│       ├── routes/
│       ├── templates/
│       └── static/
└── tests/
```

> This layout is the target for Phase 1 scaffolding. Only documentation exists today.
