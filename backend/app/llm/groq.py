import httpx

from app.llm.base import ChatMessage, LLMError, LLMUnavailable

URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqLLM:
    def __init__(self, api_key: str, model: str, timeout: float = 30):
        self.api_key, self.model, self.timeout = api_key, model, timeout
        self.name = f"groq:{model}"

    async def complete(self, system, messages: list[ChatMessage], json_mode=False, temperature=0.1):
        body = {
            "model": self.model,
            "temperature": temperature,
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(
                    URL, json=body, headers={"Authorization": f"Bearer {self.api_key}"}
                )
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"{self.name}: {type(exc).__name__} {exc}") from exc
        # 413 = request over the free-tier tokens-per-minute cap: another provider may take it
        if r.status_code in (413, 429) or r.status_code >= 500:
            raise LLMUnavailable(f"{self.name}: HTTP {r.status_code}")
        if r.status_code != 200:
            raise LLMError(f"{self.name}: HTTP {r.status_code} {r.text[:300]}")
        return r.json()["choices"][0]["message"]["content"] or ""
