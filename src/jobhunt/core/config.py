"""Configuration.

Two sources:
  - `.env`               → secrets (DB URL, API keys). Parsed by `Settings` (pydantic-settings).
  - `config/config.yaml` → behaviour (searches, filters, scoring, routing, safety).

If `config/config.yaml` is absent we fall back to `config/config.example.yaml` so the app runs
out of the box. See docs/CONFIG.md for the full reference.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = PROJECT_ROOT / "config"


# ── Secrets (.env) ───────────────────────────────────────────────────────────
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://jobhunt:jobhunt@127.0.0.1:5433/jobhunt"
    anthropic_api_key: str | None = None
    anthropic_base_url: str | None = None
    gemini_api_key: str | None = None
    log_level: str = "INFO"


# ── Behaviour (config.yaml) ──────────────────────────────────────────────────
class SearchConfig(BaseModel):
    name: str
    source: str = "linkedin"
    keywords: str
    location: str | None = None
    remote: list[str] = Field(default_factory=list)
    date_posted: str = "any"
    experience_levels: list[str] = Field(default_factory=list)
    max_pages: int = 5
    max_jobs: int = 100


class HardFilters(BaseModel):
    require_remote: bool = False
    allowed_locations: list[str] = Field(default_factory=list)
    blocked_locations: list[str] = Field(default_factory=list)
    min_salary: float | None = None
    salary_currency: str = "USD"
    require_visa_sponsorship: bool = False
    excluded_companies: list[str] = Field(default_factory=list)
    excluded_title_keywords: list[str] = Field(default_factory=list)
    seniority_in: list[str] = Field(default_factory=list)


class RubricWeights(BaseModel):
    skills: float = 0.45
    seniority: float = 0.20
    comp: float = 0.15
    location: float = 0.20


class BucketThresholds(BaseModel):
    excellent: int = 85
    good: int = 70
    review: int = 50


class TwoStage(BaseModel):
    enabled: bool = True
    boundary_band: int = 5
    always_deep_for: list[str] = Field(default_factory=lambda: ["excellent", "good"])


class ScoringConfig(BaseModel):
    resume: str = "master"
    rubric_weights: RubricWeights = Field(default_factory=RubricWeights)
    buckets: BucketThresholds = Field(default_factory=BucketThresholds)
    two_stage: TwoStage = Field(default_factory=TwoStage)


class RouteTarget(BaseModel):
    provider: str
    model: str


class LLMConfig(BaseModel):
    routing: dict[str, RouteTarget] = Field(default_factory=dict)
    fallbacks: dict[str, RouteTarget] = Field(default_factory=dict)
    temperature: float = 0.2
    max_retries: int = 2


class Caps(BaseModel):
    scrapes_per_day: int = 2
    detail_views_per_day: int = 60
    easy_apply_launches_per_day: int = 5


class WorkingHours(BaseModel):
    enabled: bool = True
    start: str = "00:00"
    end: str = "22:00"
    tz: str = "America/New_York"


class Pacing(BaseModel):
    min_action_delay_sec: float = 4
    max_action_delay_sec: float = 12
    working_hours: WorkingHours = Field(default_factory=WorkingHours)
    post_run_cooldown_min: int = 30
    post_error_cooldown_min: int = 120


class SafetyConfig(BaseModel):
    kill_switch: bool = False
    dry_run: bool = True
    headful: bool = True
    caps: Caps = Field(default_factory=Caps)
    pacing: Pacing = Field(default_factory=Pacing)


class ScheduleConfig(BaseModel):
    scrape_cron: str = "0 9 * * *"
    rescore_on_resume_change: bool = True


class AppConfig(BaseModel):
    searches: list[SearchConfig] = Field(default_factory=list)
    hard_filters: HardFilters = Field(default_factory=HardFilters)
    scoring: ScoringConfig = Field(default_factory=ScoringConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    safety: SafetyConfig = Field(default_factory=SafetyConfig)
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)


def _config_path() -> Path:
    real = CONFIG_DIR / "config.yaml"
    return real if real.exists() else CONFIG_DIR / "config.example.yaml"


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_config() -> AppConfig:
    path = _config_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return AppConfig.model_validate(data)
