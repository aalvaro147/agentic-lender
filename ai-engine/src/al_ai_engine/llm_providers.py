"""Provider adapters for AL-AI-E6 (two cloud LLM APIs + local Ollama)."""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Protocol
import urllib.error
import urllib.request


class ProviderError(RuntimeError):
    """Raised when an LLM backend fails, times out, or returns invalid output."""


class LlmCaller(Protocol):
    def __call__(self, model: str, prompt: str, *, system_prompt: str | None = None) -> str: ...


@dataclass(frozen=True)
class ProviderConfig:
    openai_compat_api_key: str | None = None
    openai_compat_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: str | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    ollama_base_url: str = "http://127.0.0.1:11434"
    timeout_seconds: float = 15.0


def _post_json(
    url: str,
    payload: dict,
    *,
    headers: dict[str, str],
    timeout_seconds: float,
) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json", **headers}
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace") if exc.fp else exc.reason
        raise ProviderError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(f"Request to {url} failed: {exc}") from exc

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"Invalid JSON response from {url}") from exc
    if not isinstance(parsed, dict):
        raise ProviderError(f"Unexpected JSON root from {url}")
    return parsed


def call_openai_compat(
    config: ProviderConfig,
    model: str,
    prompt: str,
    *,
    system_prompt: str | None = None,
) -> str:
    """Cloud API #1: OpenAI-compatible chat completions."""
    if not config.openai_compat_api_key:
        raise ProviderError("cloud_primary API key is not configured")

    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    url = f"{config.openai_compat_base_url.rstrip('/')}/chat/completions"
    data = _post_json(
        url,
        {"model": model, "messages": messages, "temperature": 0.2},
        headers={"Authorization": f"Bearer {config.openai_compat_api_key}"},
        timeout_seconds=config.timeout_seconds,
    )
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError("cloud_primary response missing choices[0].message.content") from exc
    if not isinstance(content, str) or not content.strip():
        raise ProviderError("cloud_primary returned empty content")
    return content.strip()


def call_anthropic(
    config: ProviderConfig,
    model: str,
    prompt: str,
    *,
    system_prompt: str | None = None,
) -> str:
    """Cloud API #2: Anthropic Messages API."""
    if not config.anthropic_api_key:
        raise ProviderError("cloud_secondary API key is not configured")

    payload: dict[str, object] = {
        "model": model,
        "max_tokens": 1024,
        "temperature": 0.2,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system_prompt:
        payload["system"] = system_prompt

    url = f"{config.anthropic_base_url.rstrip('/')}/messages"
    data = _post_json(
        url,
        payload,  # type: ignore[arg-type]
        headers={
            "x-api-key": config.anthropic_api_key,
            "anthropic-version": "2023-06-01",
        },
        timeout_seconds=config.timeout_seconds,
    )
    try:
        blocks = data["content"]
        text_parts = [
            block["text"]
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ]
    except (KeyError, TypeError) as exc:
        raise ProviderError("cloud_secondary response missing content blocks") from exc
    content = "\n".join(part.strip() for part in text_parts if isinstance(part, str) and part.strip())
    if not content:
        raise ProviderError("cloud_secondary returned empty content")
    return content


def call_ollama(
    config: ProviderConfig,
    model: str,
    prompt: str,
    *,
    system_prompt: str | None = None,
) -> str:
    """Local inference: Ollama /api/chat endpoint."""
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    url = f"{config.ollama_base_url.rstrip('/')}/api/chat"
    data = _post_json(
        url,
        {"model": model, "messages": messages, "stream": False},
        headers={},
        timeout_seconds=config.timeout_seconds,
    )
    try:
        content = data["message"]["content"]
    except (KeyError, TypeError) as exc:
        raise ProviderError("ollama_local response missing message.content") from exc
    if not isinstance(content, str) or not content.strip():
        raise ProviderError("ollama_local returned empty content")
    return content.strip()


def build_default_callers(config: ProviderConfig) -> dict[str, LlmCaller]:
    """Return provider callables keyed by canonical provider ID."""
    return {
        "cloud_primary": lambda model, prompt, *, system_prompt=None: call_openai_compat(
            config, model, prompt, system_prompt=system_prompt
        ),
        "cloud_secondary": lambda model, prompt, *, system_prompt=None: call_anthropic(
            config, model, prompt, system_prompt=system_prompt
        ),
        "ollama_local": lambda model, prompt, *, system_prompt=None: call_ollama(
            config, model, prompt, system_prompt=system_prompt
        ),
    }
