# Data Model

PostgreSQL is the single source of truth. SQLAlchemy ORM + Alembic migrations. All timestamps are
`timestamptz` (UTC). JSON columns are `jsonb`.

Design notes:
- **Raw payloads are preserved** (`jobs.raw_payload`) so we can re-parse without re-scraping.
- **Scores are historical** (`job_scores` is one-to-many) so rescoring after a resume change keeps
  an audit trail; the current score is the row with `is_latest = true`.
- **Manual and automated applies are the same row** (`applications.apply_method`), which is what lets
  automation replace manual later with zero business-logic change.

---

## Enums

| Enum | Values |
|---|---|
| `pipeline_status` | `discovered`, `parsed`, `scored` |
| `interest` | `undecided`, `shortlisted`, `skipped` |
| `bucket` | `excellent`, `good`, `review`, `skip` |
| `remote_type` | `remote`, `hybrid`, `onsite`, `unknown` |
| `apply_method` | `easy_apply`, `manual`, `external` *(external reserved for future ATS)* |
| `application_status` | `applying`, `applied`, `interviewing`, `offer`, `rejected`, `withdrawn`, `failed` |
| `task_type` | `scrape`, `score` *(future: `apply_prep`, `outreach`)* |
| `task_status` | `pending`, `running`, `done`, `failed` |
| `source` | `linkedin` *(future: `indeed`, …)* |

---

## Tables

### `resumes`
Stores resume versions. Parsing (`parsed`) lands in Phase 5; the table exists from Phase 1.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `name` | text | human label, e.g. "Backend-focused" |
| `is_master` | bool | exactly one master used as the default scoring baseline |
| `file_path` | text | path to the source file (PDF/DOCX), git-ignored location |
| `raw_text` | text | extracted text |
| `parsed` | jsonb | structured profile (skills, titles, years) — Phase 5 |
| `created_at` | timestamptz | |

### `jobs`
One row per unique job (after dedup).

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `source` | enum `source` | `linkedin` in V1 |
| `external_id` | text | LinkedIn job id (stable) |
| `url` | text | canonical job URL |
| `fingerprint` | text | dedup hash (see below), **unique with `source`** |
| `title` | text | |
| `company` | text | |
| `company_url` | text | nullable |
| `location` | text | raw location string |
| `remote_type` | enum `remote_type` | parsed |
| `employment_type` | text | full-time/contract/… nullable |
| `seniority` | text | nullable |
| `salary_min` / `salary_max` | numeric | nullable |
| `salary_currency` | text | nullable |
| `description_raw` | text | original HTML/markdown |
| `description_text` | text | cleaned plain text used for scoring |
| `easy_apply` | bool | drives the dashboard action |
| `apply_url` | text | external apply link when not Easy Apply |
| `posted_at` | timestamptz | nullable |
| `raw_payload` | jsonb | full scraped object, kept verbatim |
| `pipeline_status` | enum `pipeline_status` | |
| `interest` | enum `interest` | defaulted from bucket, user-overridable |
| `first_seen_at` | timestamptz | |
| `last_seen_at` | timestamptz | bumped on every re-scrape |
| `created_at` / `updated_at` | timestamptz | |

**Indexes:** unique `(source, fingerprint)`; unique `(source, external_id)`; btree on
`company`, `pipeline_status`, `interest`, `posted_at`; trigram/GIN on `title`+`company` for search.

### `job_scores`
History of LLM scores. Current = `is_latest`.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `job_id` | uuid FK → jobs | |
| `resume_id` | uuid FK → resumes | which resume it was scored against |
| `overall_score` | int | 0–100, informational |
| `bucket` | enum `bucket` | **authoritative** category |
| `sub_scores` | jsonb | e.g. `{skills:0-100, seniority:…, comp:…, location:…}` |
| `dealbreakers` | jsonb | which hard filters fired, if any |
| `rationale` | text | human-readable explanation |
| `model_used` | text | e.g. `claude-haiku`, `claude-sonnet` |
| `prompt_version` | text | for reproducibility |
| `is_latest` | bool | one true per `(job_id, resume_id)` |
| `scored_at` | timestamptz | |

**Index:** partial unique `(job_id, resume_id) WHERE is_latest`.

### `applications`
Created when you decide to apply (Easy Apply or manual). 0/1 per job in V1.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `job_id` | uuid FK → jobs | unique in V1 |
| `resume_id` | uuid FK → resumes | which resume was used |
| `status` | enum `application_status` | lifecycle |
| `apply_method` | enum `apply_method` | `easy_apply` / `manual` |
| `submitted_at` | timestamptz | nullable until submitted |
| `notes` | text | free notes |
| `created_at` / `updated_at` | timestamptz | |

### `application_events`
Status-change history for the tracker / analytics.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `application_id` | uuid FK | |
| `from_status` / `to_status` | text | |
| `detail` | jsonb | |
| `created_at` | timestamptz | |

### `screening_answers`
Drafted/stored answers to Easy Apply questions. LLM-drafted in Phase 4; table exists earlier.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `job_id` | uuid FK | |
| `question_text` | text | |
| `question_type` | text | text/select/numeric/file |
| `answer_text` | text | |
| `source` | text | `llm` or `manual` |
| `created_at` | timestamptz | |

### `scrape_runs`
One row per scrape, for history/analytics and debugging.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `source` | enum `source` | |
| `search_params` | jsonb | the query that ran |
| `status` | text | running/done/failed |
| `jobs_found` / `jobs_new` | int | |
| `started_at` / `finished_at` | timestamptz | |
| `error` | text | nullable |

### `task_queue`
The PostgreSQL-backed work queue (claimed via `FOR UPDATE SKIP LOCKED`).

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `task_type` | enum `task_type` | |
| `payload` | jsonb | task input |
| `status` | enum `task_status` | |
| `attempts` / `max_attempts` | int | retry control |
| `scheduled_at` | timestamptz | run-after time (backoff) |
| `locked_at` / `locked_by` | timestamptz / text | worker lease |
| `last_error` | text | |
| `created_at` / `updated_at` | timestamptz | |

**Index:** `(status, scheduled_at)` for the claim query.

### `audit_log`
Every automated action (scrape, score, browser navigation, apply attempt). See [`SAFETY.md`](SAFETY.md).

| Column | Type | Notes |
|---|---|---|
| `id` | uuid PK | |
| `actor` | text | `system` or `user` |
| `action` | text | e.g. `scrape.start`, `easy_apply.launch` |
| `target_type` / `target_id` | text | e.g. `job` / uuid |
| `detail` | jsonb | |
| `created_at` | timestamptz | |

---

## Deduplication

A job is identified by a **`fingerprint`** so re-scrapes don't create duplicates:

1. **Primary:** if `external_id` is present, dedup on `(source, external_id)` — exact and reliable.
2. **Fallback fingerprint** (when ids are missing/unstable): hash of
   `normalize(company) | normalize(title) | normalize(location)` where `normalize` lowercases,
   trims, collapses whitespace, and strips punctuation/seniority noise.

On ingest: **upsert.** New fingerprint → insert (`first_seen_at = last_seen_at = now`). Existing →
update `last_seen_at`, refresh volatile fields (description, easy_apply), **do not** reset scores or
application state. Near-duplicate detection (fuzzy title match) is logged for review rather than
auto-merged, to avoid silently dropping distinct postings.

---

## Migrations

Alembic, one migration per schema change, committed to `migrations/versions/`. The initial
migration (Phase 1) creates all V1 tables above. `external` apply method, `apply_prep`/`outreach`
task types, and the `screening_answers` use are present in the enums from the start so future phases
need data-only changes, not disruptive enum migrations.
