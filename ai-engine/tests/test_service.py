"""Service wiring: one AVM load per process, real valuation over HTTP."""
import pytest
from fastapi.testclient import TestClient

from al_ai_engine.avm import AvmError, Valuation as AvmValuation
from al_ai_engine.service import Settings, create_app


class StubAvm:
    def __init__(self, estimate_minor=250_000, band_bps=2000, version="avm-0.2"):
        self.estimate_minor = estimate_minor
        self.error_band_bps = band_bps
        self.version = version

    def predict(self, **features):
        band = self.error_band_bps / 10_000
        return AvmValuation(
            estimate_minor=self.estimate_minor,
            low_minor=round(self.estimate_minor * (1 - band)),
            high_minor=round(self.estimate_minor * (1 + band)),
            error_band_bps=self.error_band_bps,
            model_version=self.version,
        )


class BoomAvm:
    version = "avm-0.2"
    error_band_bps = 2000

    def predict(self, **features):
        raise AvmError("model exploded")


class FakeLoader:
    def __init__(self, model=None, error=None):
        self.model, self.error, self.calls = model, error, 0

    def __call__(self, model_dir, version):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.model


def payload(asking=350_000, loan=200_000):
    return {
        "applicationId": "APP-0001",
        "financialSpecs": {
            "loanAmountMinorUnits": loan,
            "requestedTermMonths": 300,
            "netMonthlyIncomeMinorUnits": 650_000,
            "monthlyExpensesMinorUnits": 180_000,
            "existingMonthlyDebtMinorUnits": 20_000,
        },
        "propertySpecs": {
            "askingPriceMinorUnits": asking,
            "berRating": "B2",
            "county": "Dublin",
            "propertyType": "Semi-D",
            "floorAreaSqM": 110.0,
            "bedrooms": 3,
        },
    }


def make_client(loader, **settings):
    return TestClient(create_app(Settings(**settings), loader=loader))


def test_health_reports_loaded_model():
    with make_client(FakeLoader(StubAvm())) as c:
        body = c.get("/health").json()
    assert body["avmLoaded"] is True
    assert body["modelVersion"] == "avm-0.2"
    assert body["errorBandBps"] == 2000
    assert body["valuationSource"] == "AVM"
    assert body["avmError"] is None


def test_avm_valuation_reaches_response():
    with make_client(FakeLoader(StubAvm(estimate_minor=250_000))) as c:
        r = c.post("/v1/assess-application", json=payload())
    assert r.status_code == 200
    body = r.json()
    assert body["valuationSource"] == "AVM"
    assert body["assessment"]["valuation"]["estimatedValueMinorUnits"] == 250_000
    assert body["assessment"]["valuation"]["errorBandBps"] == 2000
    assert body["assessment"]["isMock"] is True


def test_ltv_uses_lower_of_asking_and_estimate():
    with make_client(FakeLoader(StubAvm(estimate_minor=500_000))) as c:
        body = c.post("/v1/assess-application", json=payload(loan=200_000)).json()
    assert body["assessment"]["valuation"]["ltvBps"] == 5714


def test_avm_drives_decline():
    with make_client(FakeLoader(StubAvm(estimate_minor=300_000))) as c:
        body = c.post("/v1/assess-application", json=payload(loan=280_000)).json()
    assert body["assessment"]["valuation"]["ltvBps"] == 9333
    assert body["assessment"]["recommendation"] == "DECLINE"


def test_overvalued_flag_is_advisory():
    with make_client(FakeLoader(StubAvm(estimate_minor=250_000))) as c:
        body = c.post("/v1/assess-application", json=payload(loan=200_000)).json()
    assert body["assessment"]["valuation"]["overvaluedFlag"] is True
    assert body["assessment"]["recommendation"] == "APPROVE"


def test_model_loaded_once_across_requests():
    loader = FakeLoader(StubAvm())
    with make_client(loader) as c:
        for _ in range(3):
            assert c.post("/v1/assess-application", json=payload()).status_code == 200
    assert loader.calls == 1


def test_request_time_failure_returns_503():
    with make_client(FakeLoader(BoomAvm())) as c:
        r = c.post("/v1/assess-application", json=payload())
    assert r.status_code == 503
    assert "valuation unavailable" in r.json()["detail"]


def test_disabled_skips_loading_and_serves_mock():
    loader = FakeLoader(StubAvm())
    with make_client(loader, enabled=False) as c:
        body = c.post("/v1/assess-application", json=payload()).json()
        health = c.get("/health").json()
    assert loader.calls == 0
    assert body["valuationSource"] == "MOCK"
    assert health["avmLoaded"] is False


def test_required_aborts_startup():
    app = create_app(Settings(required=True), loader=FakeLoader(error=AvmError("missing")))
    with pytest.raises(AvmError):
        with TestClient(app):
            pass


def test_optional_falls_back_to_mock():
    with make_client(FakeLoader(error=AvmError("missing"))) as c:
        health = c.get("/health").json()
        body = c.post("/v1/assess-application", json=payload()).json()
    assert health["avmLoaded"] is False
    assert "AvmError" in health["avmError"]
    assert body["valuationSource"] == "MOCK"


def test_missing_field_is_422():
    bad = payload()
    del bad["financialSpecs"]["loanAmountMinorUnits"]
    with make_client(FakeLoader(StubAvm())) as c:
        assert c.post("/v1/assess-application", json=bad).status_code == 422


def test_legacy_alias_still_serves():
    with make_client(FakeLoader(StubAvm())) as c:
        r = c.post("/api/v1/assess-application", json=payload())
    assert r.status_code == 200
    assert r.json()["valuationSource"] == "AVM"