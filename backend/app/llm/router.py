"""Try providers in order; fall back on rate limits / outages (free tiers hit 429 often)."""

import logging
import time
from functools import lru_cache

from app.config import get_settings
from app.llm.base import LLM, ChatMessage, LLMResult, LLMUnavailable
from app.llm.gemini import GeminiLLM
from app.llm.groq import GroqLLM

log = logging.getLogger(__name__)


class LLMRouter:
    """Circuit breaker: a provider that just failed is skipped for `cooldown` seconds,
    so one overloaded model doesn't add a timeout to every request."""

    def __init__(self, providers: list[LLM], cooldown: float = 60.0):
        if not providers:
            raise RuntimeError("No LLM provider configured: set GEMINI_API_KEY or GROQ_API_KEY")
        self.providers = providers
        self.cooldown = cooldown
        self._down_until: dict[str, float] = {}

    def _ordered(self) -> list[LLM]:
        now = time.monotonic()
        healthy = [p for p in self.providers if self._down_until.get(p.name, 0) <= now]
        cooling = [p for p in self.providers if p not in healthy]
        return healthy + cooling  # still try cooling ones last rather than fail

    async def complete(
        self, system: str, messages: list[ChatMessage], json_mode=False, temperature=0.1
    ) -> LLMResult:
        errors = []
        for p in self._ordered():
            try:
                text = await p.complete(system, messages, json_mode, temperature)
                self._down_until.pop(p.name, None)
                return LLMResult(text, p.name)
            except LLMUnavailable as exc:
                log.warning("LLM fallback: %s", exc)
                self._down_until[p.name] = time.monotonic() + self.cooldown
                errors.append(str(exc))
        raise LLMUnavailable("All LLM providers unavailable: " + "; ".join(errors))


_override: LLMRouter | None = None


def set_llm(router: LLMRouter | None) -> None:
    """Tests inject a FakeLLM router here."""
    global _override
    _override = router


@lru_cache
def _default_router() -> LLMRouter:
    s = get_settings()
    providers: list[LLM] = []
    if s.gemini_api_key and s.llm_provider in ("auto", "gemini"):
        providers.append(GeminiLLM(s.gemini_api_key, s.gemini_model))
        if s.gemini_fallback_model:
            providers.append(GeminiLLM(s.gemini_api_key, s.gemini_fallback_model))
    if s.groq_api_key and s.llm_provider in ("auto", "groq"):
        providers.append(GroqLLM(s.groq_api_key, s.groq_model))
    return LLMRouter(providers)


def get_llm() -> LLMRouter:
    return _override or _default_router()
