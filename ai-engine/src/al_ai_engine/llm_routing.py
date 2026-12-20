"""Configurable per-agent LLM routing and fallback execution for AL-AI-E6."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Callable

from .llm_providers import LlmCaller, ProviderConfig, ProviderError, build_default_callers

KNOWN_PROVIDERS = ("cloud_primary", "cloud_secondary", "ollama_local", "deterministic")


@dataclass(frozen=True)
class AgentRoute:
    primary: str
    model: str
    fallbacks: tuple[str, ...] = ("deterministic",)
    fallback_models: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class RoutingConfig:
    default_fallback_chain: tuple[str, ...] = (
        "ollama_local",
        "cloud_primary",
        "cloud_secondary",
        "deterministic",
    )
    provider_default_models: dict[str, str] = field(
        default_factory=lambda: {
            "cloud_primary": "gpt-4o-mini",
            "cloud_secondary": "claude-3-5-haiku-latest",
            "ollama_local": "qwen2.5:7b",
            "deterministic": "rules-v1",
        }
    )
    agents: dict[str, AgentRoute] = field(default_factory=dict)

    def route_for(self, agent: str) -> AgentRoute:
        if agent in self.agents:
            return self.agents[agent]
        primary = self.default_fallback_chain[0] if self.default_fallback_chain else "deterministic"
        fallbacks = tuple(p for p in self.default_fallback_chain[1:] if p != primary)
        if "deterministic" not in fallbacks and primary != "deterministic":
            fallbacks = (*fallbacks, "deterministic")
        return AgentRoute(
            primary=primary,
            model=self.provider_default_models.get(primary, "rules-v1"),
            fallbacks=fallbacks,
        )


@dataclass(frozen=True)
class CompletionResult:
    content: str
    provider: str
    model: str
    fallback_used: bool
    errors: tuple[str, ...] = ()


def load_routing_config(path: str | Path | None) -> RoutingConfig:
    """Load routing policy from JSON, falling back to defaults if path is None/missing."""
    if path is None:
        return RoutingConfig()
    config_path = Path(path)
    if not config_path.exists():
        return RoutingConfig()

    raw = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Routing config at {config_path} must be a JSON object")

    defaults = RoutingConfig()
    raw_chain = raw.get("default_fallback_chain")
    default_chain = (
        tuple(str(p) for p in raw_chain if str(p))
        if isinstance(raw_chain, list) and raw_chain
        else defaults.default_fallback_chain
    )

    raw_models = raw.get("provider_default_models")
    provider_models = dict(defaults.provider_default_models)
    if isinstance(raw_models, dict):
        for k, v in raw_models.items():
            if isinstance(k, str) and isinstance(v, str):
                provider_models[k] = v

    agents: dict[str, AgentRoute] = {}
    raw_agents = raw.get("agents")
    if isinstance(raw_agents, dict):
        for agent_name, spec in raw_agents.items():
            if not isinstance(agent_name, str) or not isinstance(spec, dict):
                continue
            primary = str(spec.get("primary") or default_chain[0])
            model = str(spec.get("model") or provider_models.get(primary, "rules-v1"))
            raw_fallbacks = spec.get("fallbacks")
            if isinstance(raw_fallbacks, list):
                fallbacks = tuple(str(p) for p in raw_fallbacks if str(p))
            else:
                fallbacks = tuple(p for p in default_chain if p != primary)
            raw_fb_models = spec.get("fallback_models")
            fb_models = (
                {str(k): str(v) for k, v in raw_fb_models.items() if isinstance(k, str) and isinstance(v, str)}
                if isinstance(raw_fb_models, dict)
                else {}
            )
            agents[agent_name] = AgentRoute(
                primary=primary,
                model=model,
                fallbacks=fallbacks,
                fallback_models=fb_models,
            )

    return RoutingConfig(
        default_fallback_chain=default_chain,
        provider_default_models=provider_models,
        agents=agents,
    )


def invoke_with_fallback(
    agent: str,
    prompt: str,
    *,
    routing: RoutingConfig | None = None,
    provider_config: ProviderConfig | None = None,
    callers: dict[str, LlmCaller] | None = None,
    system_prompt: str | None = None,
    deterministic_fallback: Callable[[], str],
    validator: Callable[[str], bool] | None = None,
) -> CompletionResult:
    """Execute an agent prompt using its configured provider and ordered fallbacks."""
    policy = routing or RoutingConfig()
    route = policy.route_for(agent)
    active_callers = callers if callers is not None else build_default_callers(
        provider_config or ProviderConfig()
    )

    chain: list[str] = [route.primary]
    for provider in route.fallbacks:
        if provider not in chain:
            chain.append(provider)
    if "deterministic" not in chain:
        chain.append("deterministic")

    errors: list[str] = []
    for idx, provider in enumerate(chain):
        if provider == "deterministic":
            return CompletionResult(
                content=deterministic_fallback(),
                provider="deterministic",
                model=policy.provider_default_models.get("deterministic", "rules-v1"),
                fallback_used=idx > 0 or bool(errors),
                errors=tuple(errors),
            )

        caller = active_callers.get(provider)
        if caller is None:
            errors.append(f"{provider}: unregistered")
            continue

        model = (
            route.model
            if idx == 0
            else route.fallback_models.get(
                provider, policy.provider_default_models.get(provider, route.model)
            )
        )

        try:
            content = caller(model, prompt, system_prompt=system_prompt)
            if validator is not None and not validator(content):
                raise ProviderError(f"{provider} output failed validation for agent '{agent}'")
            return CompletionResult(
                content=content,
                provider=provider,
                model=model,
                fallback_used=idx > 0 or bool(errors),
                errors=tuple(errors),
            )
        except ProviderError as exc:
            errors.append(f"{provider}: {exc}")

    return CompletionResult(
        content=deterministic_fallback(),
        provider="deterministic",
        model=policy.provider_default_models.get("deterministic", "rules-v1"),
        fallback_used=True,
        errors=tuple(errors),
    )
