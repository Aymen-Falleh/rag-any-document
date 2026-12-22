"""Try providers in order; fall back on rate limits / outages (free tiers hit 429 often)."""

import logging
from functools import lru_cache

from app.config import get_settings
from app.llm.base import LLM, ChatMessage, LLMResult, LLMUnavailable
from app.llm.gemini import GeminiLLM
from app.llm.groq import GroqLLM

log = logging.getLogger(__name__)


class LLMRouter:
    def __init__(self, providers: list[LLM]):
        if not providers:
            raise RuntimeError("No LLM provider configured: set GEMINI_API_KEY or GROQ_API_KEY")
        self.providers = providers

    async def complete(
        self, system: str, messages: list[ChatMessage], json_mode=False, temperature=0.1
    ) -> LLMResult:
        errors = []
        for p in self.providers:
            try:
                text = await p.complete(system, messages, json_mode, temperature)
                return LLMResult(text, p.name)
            except LLMUnavailable as exc:
                log.warning("LLM fallback: %s", exc)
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
