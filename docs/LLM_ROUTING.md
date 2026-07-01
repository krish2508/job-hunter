# LLM Routing

You have three model families available: **Gemini Flash**, **Claude Haiku**, **Claude Sonnet**.
The routing principle:

> **Use the cheapest model that's reliable for the task. Spend on quality only where a mistake costs
> you a job or an interview.**

All routing is **config-driven** ([`CONFIG.md`](CONFIG.md)) — you can re-point any task at a
different model without code changes.

---

## Routing table (V1 active tasks in **bold**)

| Task | Model | Why |
|---|---|---|
| **Job description normalization / field extraction** (salary, location, remote, seniority) | **Gemini Flash** | High volume, cheap, structured extraction. Deterministic rules first; LLM only for ambiguous text. |
| **Hard-filter / dealbreaker classification** | **Gemini Flash** | Bulk, low-stakes — a human-gated pipeline follows. Cheapest pass. |
| **First-pass job scoring (bulk rubric)** | **Claude Haiku** | Runs on every job that survives hard filters. Cheap, good enough to bucket most jobs. |
| **Re-score boundary + top-tier jobs** | **Claude Sonnet** | Only jobs near a bucket edge or already "Excellent/Good" get the expensive accurate pass — that's where the decision actually matters. |
| Resume → structured profile *(Phase 5)* | Claude Sonnet | Infrequent (per resume version); accuracy compounds across all downstream scoring. |
| Screening-question answers *(Phase 4)* | Claude Sonnet | A wrong answer is silently disqualifying. Worth the spend even though you review. |
| Cover letters / "why fit" rationale *(future)* | Claude Sonnet | Writing quality represents you. |
| Recruiter / connection messages *(future)* | Haiku draft → Sonnet polish | Bulk drafts cheap; polish only what you'll send. |
| Company research summarization *(future)* | Gemini Flash | Long-context summarization, cheap. |

V1 actually calls LLMs for: **field extraction**, **dealbreaker classification**, and **two-stage
scoring**. Everything else is wired for later phases.

---

## Two-stage scoring (the cost lever)

```
job (passed hard filters)
   │
   ▼
[Stage 1]  Haiku rubric scorer  ──► sub_scores + overall + bucket
   │
   ├─ bucket clearly "skip"/"review" and not near a threshold ──► keep Stage-1 result
   │
   └─ bucket "excellent"/"good"  OR  overall within ±N of a threshold
            │
            ▼
        [Stage 2]  Sonnet re-score ──► authoritative sub_scores + bucket + rationale
```

- Most jobs stop at Stage 1 (cheap). Only the decision-critical minority reach Sonnet.
- The boundary band `N` and the "always re-score excellent/good" rule are configurable.
- Hard filters run **before** Stage 1, so obvious dealbreakers never cost a scoring call at all.

---

## Provider abstraction

```python
class LLMProvider(Protocol):
    def complete(self, req: LLMRequest) -> LLMResponse: ...

class LLMTask(Enum):
    EXTRACT_FIELDS, CLASSIFY_DEALBREAKERS, SCORE_FAST, SCORE_DEEP, ...

class Router:
    def model_for(self, task: LLMTask) -> LLMProvider:  # reads config routing table
        ...
```

- One `LLMProvider` implementation per backend: `providers/claude.py`, `providers/gemini.py`.
- The `Router` maps `LLMTask → provider+model` from `config.yaml`. Swapping a task's model is a
  config edit.
- Requests/responses are normalized (messages, system prompt, max tokens, temperature, JSON schema),
  so callers don't know which vendor served them.

## Structured output

Scoring and extraction request **structured JSON** (sub-scores, bucket, dealbreakers, rationale)
validated against a schema. Invalid/unparseable output is retried a bounded number of times, then the
job is marked `scored` with an error note rather than crashing the pipeline.

## Prompts

- Versioned templates under `llm/prompts/`, each stamped with a `prompt_version` recorded in
  `job_scores.prompt_version` for reproducibility.
- The scoring prompt embeds: the resume profile, the job's parsed fields + description, the **rubric
  definition**, and the **bucket thresholds** so the model's bucket and our config stay aligned.

## Cost & reliability

- **Caching:** field extraction and Stage-1 scores are stored; re-runs don't re-call the LLM unless
  the job text or resume changed.
- **Batching:** scoring tasks drain from the queue with a small bounded concurrency.
- **Fallback:** if the primary provider for a task errors/rate-limits, the router may fall back to a
  configured alternate (e.g. Sonnet→Haiku) and record `model_used` so it's visible in the dashboard.
- **Token discipline:** prompts send the cleaned `description_text`, not raw HTML, and a compact
  resume profile rather than the full document.
