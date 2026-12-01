"""FastAPI wiring: load the AVM once at startup, serve real valuations.

The valuation maths stays in Python (avm.py + mock_service.py). This module
only moves bytes: it owns the lifespan and the settings, and mounts the routes.
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Callable

from fastapi import FastAPI

from .avm import AvmModel
from .avm_loader import load_avm
from .routes import build_router

log = logging.getLogger("ai_engine.service")

Loader = Callable[[str, str], AvmModel]


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    model_dir: str = "models"
    version: str = "avm-0.2"
    enabled: bool = True
    required: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            model_dir=os.getenv("AVM_MODEL_DIR", "models"),
            version=os.getenv("AVM_VERSION", "avm-0.2"),
            enabled=_env_bool("AVM_ENABLED", True),
            required=_env_bool("AVM_REQUIRED", False),
        )


def create_app(settings: Settings | None = None, loader: Loader = load_avm) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.avm = None
        app.state.avm_error = None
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
    app.include_router(build_router())
    return app