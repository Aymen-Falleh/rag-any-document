import httpx

from app.llm.base import ChatMessage, LLMError, LLMUnavailable

BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiLLM:
    def __init__(self, api_key: str, model: str, timeout: float = 30):
        self.api_key, self.model, self.timeout = api_key, model, timeout
        self.name = f"gemini:{model}"

    async def complete(self, system, messages: list[ChatMessage], json_mode=False, temperature=0.1):
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [
                {
                    "role": "model" if m.role == "assistant" else "user",
                    "parts": [{"text": m.content}],
                }
                for m in messages
            ],
            "generationConfig": {"temperature": temperature},
        }
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(
                    f"{BASE}/{self.model}:generateContent",
                    json=body,
                    headers={"x-goog-api-key": self.api_key},
                )
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"{self.name}: {type(exc).__name__} {exc}") from exc
        if r.status_code in (404, 413, 429) or r.status_code >= 500:
            raise LLMUnavailable(f"{self.name}: HTTP {r.status_code}")
        if r.status_code != 200:
            raise LLMError(f"{self.name}: HTTP {r.status_code} {r.text[:300]}")
        data = r.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError) as exc:  # safety block / empty candidate
            raise LLMUnavailable(f"{self.name}: empty response") from exc
        return "".join(p.get("text", "") for p in parts if not p.get("thought"))
