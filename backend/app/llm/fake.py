"""Deterministic LLM for tests. Records every prompt so tests can assert on context."""

from collections.abc import Callable

from app.llm.base import ChatMessage


class FakeLLM:
    name = "fake"

    def __init__(self, responder: Callable[[str, list[ChatMessage], bool], str] | None = None):
        self.responder = responder or (
            lambda s, m, j: '{"answer": "", "evidence": []}' if j else "ok"
        )
        self.calls: list[dict] = []

    async def complete(self, system, messages, json_mode=False, temperature=0.1):
        self.calls.append({"system": system, "messages": list(messages), "json": json_mode})
        return self.responder(system, messages, json_mode)
