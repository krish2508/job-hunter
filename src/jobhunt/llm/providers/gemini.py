"""Google Gemini provider (docs/LLM_ROUTING.md).

Used for cheap, high-volume tasks (field extraction, dealbreaker classification). Requests JSON
via `response_mime_type`; callers parse and validate the text. Wired for the routing table; not on
the V1 critical scoring path (hard filters are deterministic — see pipeline/filters.py).
"""

from __future__ import annotations

from jobhunt.core.config import get_settings
from jobhunt.llm.base import LLMRequest, LLMResponse

_ALIASES = {
    "gemini-pro": "gemini-2.5-pro",
    "gemini-flash": "gemini-2.5-flash",
    "gemini-flash-lite": "gemini-2.5-flash-lite",
}


def _resolve(model: str) -> str:
    return _ALIASES.get(model, model)


class GeminiProvider:
    name = "gemini"

    def __init__(self):
        self._client = None

    def _client_lazy(self):
        if self._client is None:
            from google import genai

            key = get_settings().gemini_api_key
            if not key:
                raise RuntimeError("GEMINI_API_KEY is not set")
            self._client = genai.Client(api_key=key)
        return self._client

    def complete(self, req: LLMRequest) -> LLMResponse:
        client = self._client_lazy()
        model = _resolve(req.model)
        config: dict = {"temperature": req.temperature, "max_output_tokens": req.max_tokens}
        system = req.system
        if req.json_schema is not None:
            import json as _json

            config["response_mime_type"] = "application/json"
            system = (
                f"{system}\n\nRespond with ONLY valid JSON matching this schema:\n"
                + _json.dumps(req.json_schema, indent=2)
            )
        contents = f"{system}\n\n{req.prompt}" if system else req.prompt
        resp = client.models.generate_content(model=model, contents=contents, config=config)
        return LLMResponse(text=resp.text or "", model=model)
