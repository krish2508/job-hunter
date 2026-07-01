"""Anthropic Claude provider (docs/LLM_ROUTING.md).

Uses the Messages API with structured outputs (`output_config.format`) to force schema-valid
JSON for scoring. Model aliases in config map to the current model IDs.
"""

from __future__ import annotations

from jobhunt.core.config import get_settings
from jobhunt.llm.base import LLMRequest, LLMResponse

# config alias → current Anthropic model ID
_ALIASES = {
    "claude-haiku": "claude-haiku-4-5",
    "claude-sonnet": "claude-sonnet-4-6",
    "claude-opus": "claude-opus-4-8",
}


def _resolve(model: str) -> str:
    return _ALIASES.get(model, model)


class ClaudeProvider:
    name = "anthropic"

    def __init__(self):
        self._client = None

    def _client_lazy(self):
        if self._client is None:
            import anthropic

            settings = get_settings()
            if not settings.anthropic_api_key:
                raise RuntimeError("ANTHROPIC_API_KEY is not set")
            kwargs = {"api_key": settings.anthropic_api_key}
            if settings.anthropic_base_url:
                kwargs["base_url"] = settings.anthropic_base_url
            self._client = anthropic.Anthropic(**kwargs)
        return self._client

    def complete(self, req: LLMRequest) -> LLMResponse:
        client = self._client_lazy()
        model = _resolve(req.model)
        system = req.system
        if req.json_schema is not None:
            import json as _json
            system = (
                system
                + "\n\nYou MUST respond with ONLY valid JSON matching this schema (no markdown, "
                "no explanation, no code fences):\n"
                + _json.dumps(req.json_schema, indent=2)
            )
        resp = client.messages.create(
            model=model,
            max_tokens=req.max_tokens,
            system=system,
            messages=[{"role": "user", "content": req.prompt}],
        )
        text = next((b.text for b in resp.content if b.type == "text"), "")
        return LLMResponse(text=text, model=getattr(resp, "model", model))
