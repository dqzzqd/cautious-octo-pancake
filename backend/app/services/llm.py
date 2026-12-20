from __future__ import annotations

import json
import time

import httpx

from ..config import Settings


class LLMProvider:
    name = "mock"
    model = "mock-deterministic-v1"
    last_latency_ms: int | None = None
    last_error: str | None = None

    def complete_text(self, system: str, user: str) -> str | None:
        return None

    def complete_json(self, system: str, user: str) -> dict | None:
        return None


class MockLLMProvider(LLMProvider):
    """没有密钥时的确定性实现：调用方会回退到规则模板，不假装智能。"""

    name = "mock"
    model = "mock-deterministic-v1"


class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 20.0,
        max_retries: int = 1,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries

    def _chat(self, system: str, user: str, json_mode: bool = False) -> str | None:
        payload: dict = {
            "model": self.model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        started = time.perf_counter()
        self.last_error = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.post(
                        f"{self.base_url}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        json=payload,
                    )
                    response.raise_for_status()
                    data = response.json()
                content = data["choices"][0]["message"]["content"]
                self.last_latency_ms = int((time.perf_counter() - started) * 1000)
                return content
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"{type(exc).__name__}: {exc}"
                if attempt < self.max_retries:
                    time.sleep(0.5)
        self.last_latency_ms = int((time.perf_counter() - started) * 1000)
        return None

    def complete_text(self, system: str, user: str) -> str | None:
        return self._chat(system, user)

    def complete_json(self, system: str, user: str) -> dict | None:
        content = self._chat(system, user, json_mode=True)
        if not content:
            return None
        return parse_json_object(content)


def parse_json_object(content: str) -> dict | None:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:].strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            return None
        try:
            parsed = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None


def get_provider(settings: Settings) -> LLMProvider:
    if (
        settings.llm_provider == "openai_compatible"
        and settings.llm_base_url
        and settings.llm_api_key
        and settings.llm_model
    ):
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            timeout=settings.llm_timeout_seconds,
        )
    return MockLLMProvider()
