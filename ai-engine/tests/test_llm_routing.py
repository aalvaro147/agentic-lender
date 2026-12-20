"""Tests for AL-AI-E6 provider adapters, per-agent routing, and fallbacks."""
from __future__ import annotations

import io
import json
from pathlib import Path
import urllib.error

import pytest

from al_ai_engine.llm_providers import (
    ProviderConfig,
    ProviderError,
    call_anthropic,
    call_ollama,
    call_openai_compat,
)
from al_ai_engine.llm_routing import (
    AgentRoute,
    RoutingConfig,
    invoke_with_fallback,
    load_routing_config,
)


def test_load_committed_routing_config():
    cfg_path = Path(__file__).resolve().parents[1] / "configs" / "llm_routing.json"
    cfg = load_routing_config(cfg_path)

    assert cfg.agents["valuation_reviewer"].primary == "ollama_local"
    assert cfg.agents["valuation_reviewer"].model == "qwen2.5:7b"
    assert cfg.agents["credit_committee"].primary == "cloud_primary"
    assert cfg.agents["memo_writer"].primary == "cloud_secondary"


def test_per_agent_model_dispatch():
    routing = RoutingConfig(
        agents={
            "valuation_reviewer": AgentRoute(
                primary="ollama_local",
                model="qwen2.5:7b",
                fallbacks=("deterministic",),
            ),
            "credit_committee": AgentRoute(
                primary="cloud_primary",
                model="gpt-4o-mini",
                fallbacks=("deterministic",),
            ),
            "memo_writer": AgentRoute(
                primary="cloud_secondary",
                model="claude-3-5-haiku-latest",
                fallbacks=("deterministic",),
            ),
        }
    )
    seen: list[tuple[str, str]] = []

    def make_caller(provider: str):
        def _call(model: str, prompt: str, *, system_prompt: str | None = None) -> str:
            seen.append((provider, model))
            return f"{provider}:{model}"

        return _call

    callers = {
        "ollama_local": make_caller("ollama_local"),
        "cloud_primary": make_caller("cloud_primary"),
        "cloud_secondary": make_caller("cloud_secondary"),
    }

    r1 = invoke_with_fallback(
        "valuation_reviewer",
        "assess valuation",
        routing=routing,
        callers=callers,
        deterministic_fallback=lambda: "fallback",
    )
    r2 = invoke_with_fallback(
        "credit_committee",
        "assess credit",
        routing=routing,
        callers=callers,
        deterministic_fallback=lambda: "fallback",
    )
    r3 = invoke_with_fallback(
        "memo_writer",
        "write memo",
        routing=routing,
        callers=callers,
        deterministic_fallback=lambda: "fallback",
    )

    assert seen == [
        ("ollama_local", "qwen2.5:7b"),
        ("cloud_primary", "gpt-4o-mini"),
        ("cloud_secondary", "claude-3-5-haiku-latest"),
    ]
    assert r1.fallback_used is False
    assert r2.fallback_used is False
    assert r3.fallback_used is False


def test_primary_failure_falls_back_to_secondary_and_uses_fallback_model():
    routing = RoutingConfig(
        agents={
            "credit_committee": AgentRoute(
                primary="cloud_primary",
                model="gpt-4o-mini",
                fallbacks=("cloud_secondary", "ollama_local", "deterministic"),
                fallback_models={"cloud_secondary": "claude-3-5-haiku-latest"},
            )
        }
    )

    def fail_primary(model: str, prompt: str, *, system_prompt: str | None = None) -> str:
        raise ProviderError("503 upstream timeout")

    def ok_secondary(model: str, prompt: str, *, system_prompt: str | None = None) -> str:
        assert model == "claude-3-5-haiku-latest"
        return "secondary-memo"

    res = invoke_with_fallback(
        "credit_committee",
        "review application",
        routing=routing,
        callers={"cloud_primary": fail_primary, "cloud_secondary": ok_secondary},
        deterministic_fallback=lambda: "det-memo",
    )

    assert res.content == "secondary-memo"
    assert res.provider == "cloud_secondary"
    assert res.model == "claude-3-5-haiku-latest"
    assert res.fallback_used is True
    assert len(res.errors) == 1


def test_all_providers_fail_falls_back_to_deterministic():
    routing = RoutingConfig(
        agents={
            "memo_writer": AgentRoute(
                primary="cloud_secondary",
                model="claude-3-5-haiku-latest",
                fallbacks=("ollama_local", "cloud_primary", "deterministic"),
            )
        }
    )

    def boom(model: str, prompt: str, *, system_prompt: str | None = None) -> str:
        raise ProviderError("offline")

    res = invoke_with_fallback(
        "memo_writer",
        "draft memo",
        routing=routing,
        callers={"cloud_secondary": boom, "ollama_local": boom, "cloud_primary": boom},
        deterministic_fallback=lambda: "deterministic-memo",
    )

    assert res.content == "deterministic-memo"
    assert res.provider == "deterministic"
    assert res.model == "rules-v1"
    assert res.fallback_used is True
    assert len(res.errors) == 3


def test_validator_rejection_triggers_fallback():
    routing = RoutingConfig(
        agents={
            "valuation_reviewer": AgentRoute(
                primary="ollama_local",
                model="qwen2.5:7b",
                fallbacks=("cloud_primary", "deterministic"),
            )
        }
    )

    res = invoke_with_fallback(
        "valuation_reviewer",
        "return json",
        routing=routing,
        callers={
            "ollama_local": lambda m, p, *, system_prompt=None: "not-json",
            "cloud_primary": lambda m, p, *, system_prompt=None: '{"ok": true}',
        },
        deterministic_fallback=lambda: '{"ok": false}',
        validator=lambda out: out.startswith("{"),
    )

    assert res.provider == "cloud_primary"
    assert res.content == '{"ok": true}'
    assert res.fallback_used is True


class _FakeResponse:
    def __init__(self, body: dict):
        self._raw = json.dumps(body).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_provider_adapters_parse_responses(monkeypatch):
    def fake_urlopen(req, timeout=15.0):
        url = req.full_url
        if url.endswith("/chat/completions"):
            return _FakeResponse({"choices": [{"message": {"content": "openai-ok"}}]})
        if url.endswith("/messages"):
            return _FakeResponse({"content": [{"type": "text", "text": "anthropic-ok"}]})
        if url.endswith("/api/chat"):
            return _FakeResponse({"message": {"content": "ollama-ok"}})
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    cfg = ProviderConfig(openai_compat_api_key="k1", anthropic_api_key="k2")

    assert call_openai_compat(cfg, "gpt-4o-mini", "hi") == "openai-ok"
    assert call_anthropic(cfg, "claude-3-5-haiku-latest", "hi") == "anthropic-ok"
    assert call_ollama(cfg, "qwen2.5:7b", "hi") == "ollama-ok"


def test_provider_adapters_raise_provider_error_on_http_failure(monkeypatch):
    def boom(req, timeout=15.0):
        raise urllib.error.HTTPError(
            req.full_url, 503, "Service Unavailable", hdrs=None, fp=io.BytesIO(b"down")
        )

    monkeypatch.setattr("urllib.request.urlopen", boom)
    cfg = ProviderConfig(openai_compat_api_key="k1")

    with pytest.raises(ProviderError, match="503"):
        call_openai_compat(cfg, "gpt-4o-mini", "hi")
