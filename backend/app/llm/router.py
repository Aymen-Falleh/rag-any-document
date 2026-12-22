"""Try providers in order; fall back on rate limits / outages (free tiers hit 429 often)."""

import asyncio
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

    def __init__(
        self,
        providers: list[LLM],
        cooldown: float = 60.0,
        retry_rounds: int = 1,
        retry_wait: float = 6.0,
    ):
        if not providers:
            raise RuntimeError("No LLM provider configured: set GEMINI_API_KEY or GROQ_API_KEY")
        self.providers = providers
        self.cooldown = cooldown
        self.retry_rounds, self.retry_wait = retry_rounds, retry_wait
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
        # Free tiers rate-limit per minute; when every provider is throttled at once
        # it usually clears within seconds, so wait and try one more full round.
        for attempt in range(1 + self.retry_rounds):
            if attempt:
                await asyncio.sleep(self.retry_wait * attempt)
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


def _make(provider: str, model: str) -> LLM | None:
    s = get_settings()
    if provider == "gemini" and s.gemini_api_key:
        return GeminiLLM(s.gemini_api_key, model)
    if provider == "groq" and s.groq_api_key:
        return GroqLLM(s.groq_api_key, model)
    return None


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@lru_cache
def _default_router() -> LLMRouter:
    """Answer chain: best quality first, then every other free quota pool."""
    s = get_settings()
    specs: list[tuple[str, str]] = []
    if s.llm_provider in ("auto", "gemini"):
        specs += [("gemini", s.gemini_model)]
        specs += [("gemini", s.gemini_fallback_model)] if s.gemini_fallback_model else []
    if s.llm_provider in ("auto", "groq"):
        specs += [("groq", s.groq_model)] + [("groq", m) for m in _csv(s.groq_fallback_models)]
    return LLMRouter([p for p in (_make(*sp) for sp in specs) if p])


@lru_cache
def _planner_router() -> LLMRouter:
    specs = [tuple(x.split(":", 1)) for x in _csv(get_settings().planner_models)]
    providers = [p for p in (_make(*sp) for sp in specs if len(sp) == 2) if p]
    return LLMRouter(providers) if providers else _default_router()


def get_llm() -> LLMRouter:
    return _override or _default_router()


def get_planner_llm() -> LLMRouter:
    return _override or _planner_router()
