"""LLM provider interface + task taxonomy.

The `Router` (Phase 3) maps each `LLMTask` to a provider+model using config.yaml `llm.routing`,
so models can be swapped without code changes. See docs/LLM_ROUTING.md.

This is an interface stub — providers (Claude/Gemini) and the router land in Phase 3.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol, runtime_checkable


class LLMTask(StrEnum):
    EXTRACT_FIELDS = "extract_fields"
    CLASSIFY_DEALBREAKERS = "classify_dealbreakers"
    SCORE_FAST = "score_fast"
    SCORE_DEEP = "score_deep"
    # future: PARSE_RESUME, ANSWER_SCREENING, COVER_LETTER, OUTREACH_MESSAGE, COMPANY_RESEARCH


@dataclass(slots=True)
class LLMRequest:
    system: str
    prompt: str
    model: str = ""
    max_tokens: int = 1024
    temperature: float = 0.2
    json_schema: dict | None = None


@dataclass(slots=True)
class LLMResponse:
    text: str
    model: str
    raw: dict | None = field(default=None)


@runtime_checkable
class LLMProvider(Protocol):
    def complete(self, req: LLMRequest) -> LLMResponse:
        ...
