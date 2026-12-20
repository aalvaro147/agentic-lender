"""FastAPI wiring: load the AVM once at startup, serve real valuations.

The valuation maths stays in Python (avm.py + mock_service.py). This module
only moves bytes: it owns the lifespan and the settings, and mounts the routes.
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from fastapi import FastAPI

from .avm import AvmModel
from .avm_loader import load_avm
from .llm_providers import ProviderConfig
from .llm_routing import RoutingConfig, load_routing_config
from .routes import build_router

log = logging.getLogger("ai_engine.service")

Loader = Callable[[str, str], AvmModel]

DEFAULT_ROUTING_CONFIG_PATH = (
    Path(__file__).resolve().parents[2] / "configs" / "llm_routing.json"
)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    model_dir: str = "models"
    version: str = "avm-0.2"
    enabled: bool = True
    required: bool = False
    llm_routing_config_path: str = str(DEFAULT_ROUTING_CONFIG_PATH)
    openai_compat_api_key: str | None = None
    openai_compat_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: str | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    ollama_base_url: str = "http://127.0.0.1:11434"
    llm_timeout_seconds: float = 15.0

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            model_dir=os.getenv("AVM_MODEL_DIR", "models"),
            version=os.getenv("AVM_VERSION", "avm-0.2"),
            enabled=_env_bool("AVM_ENABLED", True),
            required=_env_bool("AVM_REQUIRED", False),
            llm_routing_config_path=os.getenv(
                "LLM_ROUTING_CONFIG_PATH", str(DEFAULT_ROUTING_CONFIG_PATH)
            ),
            openai_compat_api_key=os.getenv("OPENAI_COMPAT_API_KEY") or None,
            openai_compat_base_url=os.getenv(
                "OPENAI_COMPAT_BASE_URL", "https://api.openai.com/v1"
            ),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
            anthropic_base_url=os.getenv(
                "ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1"
            ),
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            llm_timeout_seconds=_env_float("LLM_TIMEOUT_SECONDS", 15.0),
        )

    def build_provider_config(self) -> ProviderConfig:
        return ProviderConfig(
            openai_compat_api_key=self.openai_compat_api_key,
            openai_compat_base_url=self.openai_compat_base_url,
            anthropic_api_key=self.anthropic_api_key,
            anthropic_base_url=self.anthropic_base_url,
            ollama_base_url=self.ollama_base_url,
            timeout_seconds=self.llm_timeout_seconds,
        )

    def build_routing_config(self) -> RoutingConfig:
        return load_routing_config(self.llm_routing_config_path)


def create_app(settings: Settings | None = None, loader: Loader = load_avm) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.avm = None
        app.state.avm_error = None
        app.state.llm_provider_config = settings.build_provider_config()
        app.state.llm_routing = settings.build_routing_config()
        if settings.enabled:
            try:
                app.state.avm = loader(settings.model_dir, settings.version)
            except Exception as exc:  # noqa: BLE001 - surfaced via /health
                app.state.avm_error = f"{type(exc).__name__}: {exc}"
                if settings.required:
                    log.error("AVM required but unavailable: %s", app.state.avm_error)
                    raise
                log.error(
                    "AVM unavailable, serving mock valuations: %s", app.state.avm_error
                )
        else:
            log.info("AVM disabled by configuration; serving mock valuations")
        try:
            yield
        finally:
            app.state.avm = None

    app = FastAPI(title="AL-AI Engine", version="0.2.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.avm = None
    app.state.avm_error = None
    app.state.llm_provider_config = settings.build_provider_config()
    app.state.llm_routing = settings.build_routing_config()
    app.include_router(build_router())
    return app
