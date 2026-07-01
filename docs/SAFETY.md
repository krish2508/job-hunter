# Safety

This tool automates your **real LinkedIn account**. The worst-case outcome is not a failed run — it
is your **primary professional account getting restricted or banned mid-job-search**. Every default
favors *low and slow* and *human-in-the-loop*. This document is normative: the code must enforce it.

---

## 1. The non-negotiables (V1)

1. **No automated job submission.** The app never clicks the final Submit. Easy Apply is
   assisted-only: it opens the application; **you** review and submit.
2. **No write actions beyond opening the apply flow.** No connection requests, no messages, no
   profile edits in V1.
3. **One session, one identity, serial actions.** A single browser context, one page action at a
   time. Never parallel tabs/sessions on the account.
4. **No programmatic password login.** Login is manual and interactive once; sessions are reused.
   On any checkpoint/logout, **stop** and ask for re-login — never auto-retry into a security wall.

---

## 2. Rate limiting & pacing

Enforced centrally in `core/safety.py`; every browser action goes through it.

- **Daily caps** (config, conservative defaults): max scrapes/day, max job detail views/day, max
  Easy-Apply launches/day. When a cap is hit, further actions of that type are blocked until reset.
- **Human-paced delays:** randomized think-time between actions and between scroll steps (not fixed
  intervals — fixed cadence is itself a bot signal).
- **Working-hours window:** optional config to only act during plausible hours; no 3 a.m. bursts.
- **Cooldowns:** after a run, a minimum gap before the next; longer cooldown after any error.

## 3. Kill switch

- A single global flag (config + a dashboard toggle) that, when off, **blocks all browser
  automation immediately**. Checked before every action, not just at task start.
- Tripped automatically on: detected checkpoint/login wall, repeated structural selector failures, or
  exceeding an error threshold within a window.

## 4. Dry-run mode

- A config flag that runs the full pipeline **without performing real browser write/navigation side
  effects** where applicable: scrapes can run in a "plan only" mode that logs the search URLs and
  intended actions, and the Easy Apply flow can open to review without being counted as an apply.
- Used to validate selectors/config changes safely before pointing at the live account.

## 5. Audit log

- **Every automated action** writes an `audit_log` row (`actor`, `action`, `target`, `detail`,
  timestamp): scrape start/stop, each detail fetch, each Easy Apply launch, each LLM call category,
  kill-switch trips, cap hits.
- The dashboard surfaces this as a searchable activity feed — you can always answer "what did the
  bot do, and when".

## 6. Failure handling discipline

- Distinguish **transient** (retry with backoff), **structural** (stop + alert, layout changed), and
  **account** (stop immediately, cooldown) failures — see [`SCRAPER.md`](SCRAPER.md) §11.
- Bounded retries only; no aggressive hammering. Backoff lengthens after each failure.
- On account-level signals, escalate to "human attention required" and halt automation.

## 7. Secrets & credentials

- API keys (`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) and `DATABASE_URL` live in `.env`, loaded via
  `pydantic-settings`. Never committed, never logged, never sent to an LLM.
- LinkedIn session data (`user_data_dir`/`storage_state`) is git-ignored and treated as a credential.
- LLM prompts receive job text and a **resume profile** — never your passwords or session tokens.

## 8. PII & data retention

- The database holds sensitive personal data: your resume, and a complete map of everywhere you've
  applied. It is local-only; do not expose the dashboard beyond `localhost` without adding auth.
- Retention: keep everything (low personal volume), soft-delete where deletion is offered. Raw
  scraped payloads are retained to allow offline re-parsing.
- If you ever back up the DB, the backup is as sensitive as the DB — encrypt it.

## 9. Legal / ToS

- Automating LinkedIn violates its User Agreement and may breach local laws on automated access.
  This is a **personal-use** tool and you accept that risk. The safeguards above reduce — but do not
  eliminate — the chance of account action. When in doubt, run read-only (scrape + score) and apply
  by hand.

---

## Defaults summary (tune in `config.yaml`)

| Knob | Conservative default |
|---|---|
| Max scrapes / day | 1–2 |
| Max job detail views / day | low (tens, not hundreds) |
| Max Easy-Apply launches / day | single digits |
| Delay between actions | randomized, several seconds+ |
| Working hours | enabled, daytime |
| Headful scraping | on (looks more human) |
| Dry-run | on until you've validated config |
| Auto-submit | **off and not implemented** |
