"""HTTP routes mounted by service.create_app."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from . import __version__
from .avm import AvmError
from .mock_service import assess
from .schemas import AssessmentInput, AssessmentResponse, ValuationSource
from .valuation import build_valuation

log = logging.getLogger("al_ai_engine.routes")

VALUATION_ERRORS = (
    AvmError, KeyError, TypeError, ZeroDivisionError, ValueError, RuntimeError,
)


def build_router() -> APIRouter:
    router = APIRouter()

    def _assess(payload: AssessmentInput, request: Request) -> AssessmentResponse:
        avm = getattr(request.app.state, "avm", None)
        valuation = None
        try:
            if avm is not None:
                valuation = build_valuation(avm, payload.model_dump(mode="json"))
            result = assess(payload, valuation=valuation)
        except VALUATION_ERRORS as exc:
            log.error("%s: valuation failed: %s", payload.applicationId, exc)
            raise HTTPException(
                status_code=503, detail=f"valuation unavailable: {exc}"
            ) from exc
        return AssessmentResponse(
            applicationId=payload.applicationId,
            aiAssessment=result,
        )

    @router.get("/health", tags=["meta"])
    def health(request: Request) -> dict:
        avm = getattr(request.app.state, "avm", None)
        settings = getattr(request.app.state, "settings", None)
        payload: dict = {
            "status": "ok",
            "version": __version__,
            "avmLoaded": avm is not None,
            "modelVersion": avm.version if avm is not None else None,
            "errorBandBps": avm.error_band_bps if avm is not None else None,
            "valuationSource": (ValuationSource.AVM if avm is not None else ValuationSource.MOCK).value,
            "avmError": getattr(request.app.state, "avm_error", None),
        }
        if settings is not None:
            payload["avmEnabled"] = getattr(settings, "enabled", None)
        return payload

    @router.post("/v1/assess-application", response_model=AssessmentResponse, tags=["assessment"])
    def assess_application(payload: AssessmentInput, request: Request) -> AssessmentResponse:
        return _assess(payload, request)

    @router.post(
        "/api/v1/assess-application",
        response_model=AssessmentResponse,
        include_in_schema=False,
        deprecated=True,
    )
    def assess_application_legacy(payload: AssessmentInput, request: Request) -> AssessmentResponse:
        return _assess(payload, request)

    @router.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/docs")

    return router
