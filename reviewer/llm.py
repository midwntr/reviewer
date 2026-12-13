from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from pathlib import Path
from typing import Protocol

from .diff import parse_diff
from .heuristics import suspicion_findings

DIFF_START = "<<<DIFF>>>"
DIFF_END = "<<<END DIFF>>>"

# Bump when prompts or the mock model change so stale cached answers miss.
CACHE_VERSION = "reviewer-cache-v1"


class LLMClient(Protocol):
    name: str

    def complete(self, prompt: str) -> str: ...


def extract_between(text: str, start: str, end: str) -> str:
    begin = text.find(start)
    if begin == -1:
        return ""
    begin += len(start)
    finish = text.find(end, begin)
    if finish == -1:
        return text[begin:]
    return text[begin:finish]


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class MockLLM:
    """Deterministic offline stand-in for a chat model.

    It reads the diff from the prompt and applies the same rule set as the
    heuristic fallback. It never sees labels or expected lines.
    """

    name = "mock-deterministic-v1"

    def complete(self, prompt: str) -> str:
        diff_text = extract_between(prompt, DIFF_START, DIFF_END)
        findings = suspicion_findings(parse_diff(diff_text)) if diff_text else []
        return json.dumps([finding.to_dict() for finding in findings])


class CachedLLM:
    """Cache completions by prompt hash so scores are reproducible offline."""

    def __init__(self, inner: LLMClient, cache_path: str | Path, record: bool = False) -> None:
        self.inner = inner
        self.path = Path(cache_path)
        self.record = record
        self.name = f"cached({inner.name})"
        self._data: dict[str, str] = {}
        if self.path.exists():
            self._data = json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(dict(sorted(self._data.items())), indent=2) + "\n", encoding="utf-8"
        )

    def complete(self, prompt: str) -> str:
        key = hashlib.sha256(f"{CACHE_VERSION}:{prompt}".encode("utf-8")).hexdigest()
        if key in self._data:
            return self._data[key]
        response = self.inner.complete(prompt)
        if self.record:
            self._data[key] = response
            self._save()
        return response


class OpenAICompatLLM:
    """Adapter for any OpenAI-compatible ``/chat/completions`` endpoint."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        max_calls: int = 40,
        timeout: float = 60.0,
        price_per_mtok: float = 0.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.max_calls = max_calls
        self.timeout = timeout
        self.price_per_mtok = price_per_mtok
        self.calls = 0
        self.tokens = 0
        self.name = f"openai-compatible:{model}"

    @classmethod
    def from_env(cls) -> "OpenAICompatLLM":
        api_key = os.environ.get("REVIEWER_API_KEY") or os.environ.get("OPENAI_API_KEY", "")
        if not api_key:
            raise RuntimeError("REVIEWER_API_KEY or OPENAI_API_KEY is required")
        return cls(
            api_key=api_key,
            base_url=os.environ.get("REVIEWER_BASE_URL", "https://api.openai.com/v1"),
            model=os.environ.get("REVIEWER_MODEL", "gpt-4o-mini"),
            max_calls=int(os.environ.get("REVIEWER_MAX_CALLS", "40")),
            price_per_mtok=float(os.environ.get("REVIEWER_PRICE_PER_MTOK", "0")),
        )

    def cost_usd(self) -> float:
        return round(self.tokens / 1_000_000 * self.price_per_mtok, 6)

    def complete(self, prompt: str) -> str:
        if self.calls >= self.max_calls:
            raise RuntimeError(f"spending cap reached: {self.max_calls} calls")
        self.calls += 1
        self.tokens += estimate_tokens(prompt)
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "user", "content": prompt}],
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "content-type": "application/json",
                "authorization": f"Bearer {self.api_key}",
            },
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        return body["choices"][0]["message"]["content"]
