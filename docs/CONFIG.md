# Configuration

Two files:

- **`config/config.yaml`** — behaviour (search, filters, scoring, routing, safety). Human-edited,
  committed as `config.example.yaml`, your real `config.yaml` is git-ignored.
- **`.env`** — secrets only. Loaded via `pydantic-settings`. Never committed.

Config is loaded once at startup and validated with Pydantic; invalid config fails fast with a clear
error.

---

## `.env`

```dotenv
# Database
DATABASE_URL=postgresql+psycopg://jobhunt:jobhunt@localhost:5432/jobhunt

# LLM providers
ANTHROPIC_API_KEY=sk-ant-...
GEMINI_API_KEY=...

# App
LOG_LEVEL=INFO
```

See `.env.example`.

---

## `config/config.yaml`

```yaml
# ── Job search ───────────────────────────────────────────────────────────────
searches:
  - name: "Backend Python — Remote"
    source: linkedin
    keywords: "Python Backend Engineer"
    location: "United States"
    remote: [remote, hybrid]          # remote | hybrid | onsite
    date_posted: "past_week"          # past_24h | past_week | past_month | any
    experience_levels: [mid, senior]  # internship|entry|associate|mid|senior|director
    max_pages: 5
    max_jobs: 100                      # hard cap per run (bounded by safety caps too)

# ── Hard filters (run BEFORE scoring; cheap rejects) ─────────────────────────
hard_filters:
  require_remote: false
  allowed_locations: ["United States", "Remote"]
  blocked_locations: []
  min_salary: null                    # e.g. 120000; null = ignore
  salary_currency: "USD"
  require_visa_sponsorship: false     # true → drop jobs that exclude sponsorship
  excluded_companies: ["SomeCompany"]
  excluded_title_keywords: ["clearance", "intern"]
  seniority_in: [mid, senior]

# ── Scoring & buckets ────────────────────────────────────────────────────────
scoring:
  resume: "master"                    # which resume version to score against
  rubric_weights:                     # informational; bucket is authoritative
    skills: 0.45
    seniority: 0.20
    comp: 0.15
    location: 0.20
  buckets:                            # overall_score → bucket
    excellent: 85
    good: 70
    review: 50
    # below review → skip
  two_stage:
    enabled: true
    boundary_band: 5                  # re-score with Sonnet within ±N of a threshold
    always_deep_for: [excellent, good]

# ── LLM routing (task → provider/model) ──────────────────────────────────────
llm:
  routing:
    extract_fields:       { provider: gemini,    model: gemini-flash }
    classify_dealbreakers:{ provider: gemini,    model: gemini-flash }
    score_fast:           { provider: anthropic, model: claude-haiku }
    score_deep:           { provider: anthropic, model: claude-sonnet }
  fallbacks:
    score_deep: { provider: anthropic, model: claude-haiku }
  temperature: 0.2
  max_retries: 2

# ── Safety (see SAFETY.md) ───────────────────────────────────────────────────
safety:
  kill_switch: false                  # true = block all browser automation
  dry_run: true                       # plan-only until validated
  headful: true
  caps:
    scrapes_per_day: 2
    detail_views_per_day: 60
    easy_apply_launches_per_day: 5
  pacing:
    min_action_delay_sec: 4
    max_action_delay_sec: 12
    working_hours: { enabled: true, start: "08:00", end: "22:00", tz: "America/New_York" }
    post_run_cooldown_min: 30
    post_error_cooldown_min: 120

# ── Scheduler ────────────────────────────────────────────────────────────────
schedule:
  scrape_cron: "0 9 * * *"            # daily 09:00 (respects working_hours + caps)
  rescore_on_resume_change: true
```

---

## Notes on key sections

- **`searches`** — list of saved searches; each maps to `SearchParams` for the LinkedIn source.
  Adding a future source = add an entry with a different `source`.
- **`hard_filters`** — applied in `pipeline/filters.py` before any LLM scoring, so dealbreakers cost
  zero tokens. Anything ambiguous (e.g. sponsorship buried in prose) is escalated to the cheap
  Gemini `classify_dealbreakers` task.
- **`scoring.buckets`** — the thresholds the dashboard and the scoring prompt both use, keeping LLM
  output and app categorization aligned. Buckets are V1's prioritization mechanism; **no automation
  is keyed off them** (all applies are human-initiated).
- **`llm.routing`** — the single source of truth for which model runs which task
  ([`LLM_ROUTING.md`](LLM_ROUTING.md)). Change a model here, not in code.
- **`safety`** — enforced by `core/safety.py`. Start with `dry_run: true` and conservative `caps`;
  loosen only once you trust the setup. See [`SAFETY.md`](SAFETY.md).
