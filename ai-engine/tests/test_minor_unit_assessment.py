from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from al_ai_engine.main import app
from al_ai_engine.mock_service import assess
from al_ai_engine.schemas import AssessmentInput

FIXED_TIME = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def avm_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    class _DummyAvm:
        version = "avm-0.2"
        error_band_bps = 1200

    monkeypatch.setattr(app.state, "avm", _DummyAvm(), raising=False)
    monkeypatch.setattr(
        "al_ai_engine.routes.build_valuation",
        lambda avm, doc: {
            "estimatedValueMinorUnits": 34000000,
            "valueLowMinorUnits": 30000000,
            "valueHighMinorUnits": 38000000,
            "errorBandBps": 1200,
            "errorBandMeaning": "median absolute % error on held-out test set",
            "askingVsEstimateBps": 294,
            "valuationSource": "AVM",
            "modelVersion": "avm-0.2",
            "targetMeaning": "AVM asking-price estimate",
        },
    )
    return TestClient(app)


@pytest.fixture
def payload() -> dict:
    return {
        "applicationId": "APP-MINOR-1",
        "financialSpecs": {
            "loanAmountMinorUnits": 25000000,
            "requestedTermMonths": 300,
            "netMonthlyIncomeMinorUnits": 650000,
            "monthlyExpensesMinorUnits": 150000,
            "existingMonthlyDebtMinorUnits": 0,
        },
        "propertySpecs": {
            "askingPriceMinorUnits": 35000000,
            "berRating": "B2",
            "county": "Dublin",
        },
    }


@pytest.fixture
def application(payload: dict) -> AssessmentInput:
    return AssessmentInput.model_validate(payload)


def test_ber_discount_cannot_make_rate_negative(client: TestClient, payload: dict) -> None:
    payload["propertySpecs"]["berRating"] = "A1"
    r = client.post("/v1/assess-application", json=payload)
    assert r.status_code == 200
    assert r.json()["aiAssessment"]["affordability"]["aprBps"] >= 0


def test_assessment_output_is_marked_as_mock(client: TestClient, payload: dict) -> None:
    a = client.post("/v1/assess-application", json=payload).json()["aiAssessment"]
    assert a["isMock"] is True
    assert a["valuation"]["valuationSource"] == "MOCK"


def test_avm_valuation_keeps_committee_mock(avm_client: TestClient, payload: dict) -> None:
    a = avm_client.post("/v1/assess-application", json=payload).json()["aiAssessment"]
    assert a["valuation"]["valuationSource"] == "AVM"
    assert a["valuation"]["modelVersion"] == "avm-0.2"
    assert a["isMock"] is True


def test_assess_marks_output_as_mock(application: AssessmentInput) -> None:
    result = assess(application, now=FIXED_TIME)
    assert result.isMock is True
    assert result.createdAt == FIXED_TIME
    assert result.modelVersion == "mock-0.2"
    assert result.valuation.modelVersion == result.modelVersion
    assert any("MOCK" in w for w in result.warnings)
    assert "underwriter review" in result.creditMemo


def test_mock_valuation_and_ltv(application: AssessmentInput) -> None:
    result = assess(application, now=FIXED_TIME)
    assert result.valuation.ltvBps > 0
