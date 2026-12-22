from dataclasses import dataclass
from typing import Protocol


class LLMUnavailable(Exception):
    """Provider is rate-limited, overloaded or unreachable: try the next one."""


class LLMError(Exception):
    """Non-retryable provider error (bad request, auth)."""


@dataclass
class ChatMessage:
    role: str  # "user" | "assistant"
    content: str


@dataclass
class LLMResult:
    text: str
    provider: str


class LLM(Protocol):
    name: str

    async def complete(
        self,
        system: str,
        messages: list[ChatMessage],
        json_mode: bool = False,
        temperature: float = 0.1,
    ) -> str: ...
