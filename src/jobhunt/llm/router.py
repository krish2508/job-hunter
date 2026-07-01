"""LLM router — maps each task to a provider + model from config (docs/LLM_ROUTING.md).

Swapping a task's model is a config edit, not a code change. On provider error, falls back to the
configured fallback target (if any), recording which model actually served the request.
"""

from __future__ import annotations

from jobhunt.core.config import LLMConfig, get_config
from jobhunt.core.logging import get_logger
from jobhunt.llm.base import LLMProvider, LLMRequest, LLMResponse, LLMTask
from jobhunt.llm.providers.claude import ClaudeProvider
from jobhunt.llm.providers.gemini import GeminiProvider

log = get_logger("jobhunt.llm")

_PROVIDERS = {"anthropic": ClaudeProvider, "gemini": GeminiProvider}


class Router:
    def __init__(self, config: LLMConfig):
        self.config = config
        self._instances: dict[str, LLMProvider] = {}

    def _provider(self, name: str) -> LLMProvider:
        if name not in self._instances:
            if name not in _PROVIDERS:
                raise ValueError(f"unknown LLM provider {name!r}")
            self._instances[name] = _PROVIDERS[name]()
        return self._instances[name]

    def complete(
        self,
        task: LLMTask,
        *,
        system: str,
        prompt: str,
        json_schema: dict | None = None,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        route = self.config.routing.get(task.value)
        if route is None:
            raise ValueError(f"no routing configured for task {task.value!r}")
        req = LLMRequest(
            system=system,
            prompt=prompt,
            model=route.model,
            max_tokens=max_tokens,
            temperature=self.config.temperature,
            json_schema=json_schema,
        )
        try:
            return self._provider(route.provider).complete(req)
        except Exception as exc:  # noqa: BLE001 - try fallback before giving up
            fb = self.config.fallbacks.get(task.value)
            if fb is None:
                raise
            log.warning("Task %s failed on %s (%r); falling back to %s/%s",
                        task.value, route.provider, exc, fb.provider, fb.model)
            req.model = fb.model
            return self._provider(fb.provider).complete(req)


def get_router() -> Router:
    return Router(get_config().llm)
