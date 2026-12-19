"""One small client for any OpenAI-compatible chat API (Groq, Ollama, OpenAI...)."""

from __future__ import annotations

import json
import logging
import re
import time

import httpx

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, base_url: str, model: str, api_key: str | None = None, timeout: float = 120.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    @property
    def label(self) -> str:
        host = re.sub(r"^https?://", "", self.base_url).split("/")[0]
        return f"{self.model} @ {host}"

    def chat(self, system: str, user: str, *, json_mode: bool = False, temperature: float = 0.0) -> str:
        body = {
            "model": self.model,
            "temperature": temperature,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

        last_error: Exception | None = None
        for attempt in range(4):
            try:
                r = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=self.timeout)
                if r.status_code == 429 or r.status_code >= 500:
                    raise LLMError(f"HTTP {r.status_code}: {r.text[:200]}")
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"] or ""
            except (httpx.HTTPError, LLMError, KeyError) as exc:
                last_error = exc
                wait = 2 ** attempt
                log.warning("LLM call failed (%s), retrying in %ss", exc, wait)
                time.sleep(wait)
        raise LLMError(f"LLM unavailable after retries: {last_error}")

    def chat_json(self, system: str, user: str) -> dict:
        """Chat and parse a JSON object, repairing the common failure modes."""
        last = ""
        for attempt in range(3):
            prompt = user if attempt == 0 else (
                user + "\n\nYour previous reply was not valid JSON. Reply with ONE JSON object only."
            )
            try:
                last = self.chat(system, prompt, json_mode=True)
            except LLMError:
                if attempt == 2:
                    raise
                continue
            parsed = parse_json_object(last)
            if parsed is not None:
                return parsed
        raise LLMError(f"Model never returned valid JSON. Last reply: {last[:300]}")


def parse_json_object(text: str) -> dict | None:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)  # qwen3 reasoning
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else {"items": value}
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None
