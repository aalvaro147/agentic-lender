"""HTTP routes. Mounted by service.create_app; no business logic lives here."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request

from .avm import AvmError
from .firestore_adapter import build_valuation
from .mock_service import assess
from .schemas import AssessmentInput, AssessmentResponse

log = logging.getLogger("ai_engine.routes")

# Anything a valuation can raise for one bad application; all become a 503.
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
                valuation = build_valuation(avm, payload.model_dump())
            result = assess(payload, valuation=valuation)
        except VALUATION_ERRORS as exc:
            log.error("%s: valuation failed: %s", payload.applicationId, exc)
            raise HTTPException(
                status_code=503, detail=f"valuation unavailable: {exc}"
            ) from exc
        return AssessmentResponse(
            applicationId=payload.applicationId,
            aiAssessment=result,
            valuationSource=result.valuation.valuationSource,
            modelVersion=result.valuation.modelVersion,
        )

    @router.get("/health")
    def health(request: Request) -> dict:
        avm = getattr(request.app.state, "avm", None)
        settings = request.app.state.settings
        return {
            "status": "ok",
            "avmEnabled": settings.enabled,
            "avmLoaded": avm is not None,
            "modelVersion": avm.version if avm is not None else None,
            "errorBandBps": avm.error_band_bps if avm is not None else None,
            "valuationSource": "AVM" if avm is not None else "MOCK",
            "avmError": request.app.state.avm_error,
        }

    @router.post("/v1/assess-application", response_model=AssessmentResponse)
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

    return router