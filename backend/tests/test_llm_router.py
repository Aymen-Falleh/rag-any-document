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
    r = asyncio.run(LLMRouter([Down(), fake]).complete("sys", [ChatMessage("user", "hi")]))
    assert (r.text, r.provider) == ("from fake", "fake")
    assert fake.calls[0]["messages"][0].content == "hi"


def test_all_down_raises():
    with pytest.raises(LLMUnavailable):
        asyncio.run(LLMRouter([Down(), Down()]).complete("s", []))


def test_circuit_breaker_skips_recently_failed_provider():
    class Flaky:
        name = "flaky"
        calls = 0

        async def complete(self, *a, **k):
            Flaky.calls += 1
            raise LLMUnavailable("503")

    fake = FakeLLM(lambda s, m, j: "ok")
    router = LLMRouter([Flaky(), fake], cooldown=60)
    for _ in range(3):
        assert asyncio.run(router.complete("s", [])).provider == "fake"
    assert Flaky.calls == 1  # skipped while cooling down
