import asyncio

import pytest

from app.llm.base import ChatMessage, LLMUnavailable
from app.llm.fake import FakeLLM
from app.llm.router import LLMRouter


class Down:
    name = "down"

    async def complete(self, *a, **k):
        raise LLMUnavailable("429")


def test_fallback_to_next_provider():
    fake = FakeLLM(lambda s, m, j: "from fake")
    r = asyncio.run(
        LLMRouter([Down(), fake], retry_wait=0).complete("sys", [ChatMessage("user", "hi")])
    )
    assert (r.text, r.provider) == ("from fake", "fake")
    assert fake.calls[0]["messages"][0].content == "hi"


def test_all_down_raises():
    with pytest.raises(LLMUnavailable):
        asyncio.run(LLMRouter([Down(), Down()], retry_wait=0).complete("s", []))


def test_circuit_breaker_skips_recently_failed_provider():
    class Flaky:
        name = "flaky"
        calls = 0

        async def complete(self, *a, **k):
            Flaky.calls += 1
            raise LLMUnavailable("503")

    fake = FakeLLM(lambda s, m, j: "ok")
    router = LLMRouter([Flaky(), fake], cooldown=60, retry_wait=0)
    for _ in range(3):
        assert asyncio.run(router.complete("s", [])).provider == "fake"
    assert Flaky.calls == 1  # skipped while cooling down


def test_retries_a_round_when_everything_is_throttled():
    class Throttled:
        name = "throttled"
        calls = 0

        async def complete(self, *a, **k):
            Throttled.calls += 1
            if Throttled.calls == 1:
                raise LLMUnavailable("429")
            return "ok after wait"

    r = asyncio.run(LLMRouter([Throttled()], retry_wait=0).complete("s", []))
    assert r.text == "ok after wait" and Throttled.calls == 2
