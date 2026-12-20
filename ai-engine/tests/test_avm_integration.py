"""AVM integration: valuation -> verified LTV -> recommendation, advisory flag."""
from datetime import datetime, timezone

from al_ai_engine.avm import AvmError, Valuation as AvmValuation
from al_ai_engine.firestore_adapter import InMemoryStore, process_application
from al_ai_engine.mock_service import AssessmentConfig, assess
from al_ai_engine.schemas import AssessmentInput, Recommendation

NOW = datetime(2026, 11, 7, tzinfo=timezone.utc)


class StubAvm:
    """Stands in for AvmModel and returns a fixed valuation."""

    def __init__(self, estimate_minor, band_bps=2000, version="avm-test"):
        self.estimate_minor = estimate_minor
        self.band_bps = band_bps
        self.version = version
        self.calls = 0

    def predict(self, **features):
        self.calls += 1
        band = self.band_bps / 10_000
        return AvmValuation(
            estimate_minor=self.estimate_minor,
            low_minor=round(self.estimate_minor * (1 - band)),
            high_minor=round(self.estimate_minor * (1 + band)),
            error_band_bps=self.band_bps,
            model_version=self.version,
        )


class BoomAvm:
    def predict(self, **features):
        raise AvmError("model exploded")


def payload(asking=350_000, loan=200_000):
    return AssessmentInput.model_validate({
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
    })


def valuation_dict(estimate=250_000, band_bps=2000, version="avm-test"):
    band = band_bps / 10_000
    return {
        "estimatedValueMinorUnits": estimate,
        "valueLowMinorUnits": round(estimate * (1 - band)),
        "valueHighMinorUnits": round(estimate * (1 + band)),
        "errorBandBps": band_bps,
        "modelVersion": version,
        "targetMeaning": "Daft.ie asking-price model, not a professional valuation",
    }


def doc(asking=350_000, loan=200_000):
    return {
        "status": "APPLIED",
        "borrowerId": "ignored-by-engine",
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


def test_mock_path_is_unchanged():
    a = assess(payload(), now=NOW)
    assert a.isMock is True
    assert a.valuation.valuationSource == "MOCK"
    assert a.valuation.estimatedValueMinorUnits == 350_000 * 97 // 100
    assert a.valuation.valueLowMinorUnits is None
    assert a.valuation.errorBandBps is None


def test_avm_valuation_drives_ltv_and_recommendation():
    a = assess(payload(loan=280_000), now=NOW,
               valuation=valuation_dict(estimate=300_000))
    assert a.valuation.valuationSource == "AVM"
    assert a.valuation.modelVersion == "avm-test"
    assert a.valuation.ltvBps == (280_000 * 10_000 + 150_000) // 300_000
    assert a.recommendation is Recommendation.DECLINE


def test_ltv_uses_lower_of_asking_and_estimate():
    a = assess(payload(asking=350_000, loan=200_000), now=NOW,
               valuation=valuation_dict(estimate=500_000))
    assert a.valuation.ltvBps == (200_000 * 10_000 + 175_000) // 350_000


def test_overvalued_flag_is_advisory():
    a = assess(payload(loan=200_000), now=NOW,
               valuation=valuation_dict(estimate=250_000))
    assert a.valuation.overvaluedFlag is True
    assert a.recommendation is Recommendation.APPROVE
    assert any("advisory" in w for w in a.warnings)


def test_overvalued_can_be_made_binding_for_a_future_rule():
    cfg = AssessmentConfig(overvalued_advisory=False)
    a = assess(payload(loan=200_000), cfg, now=NOW,
               valuation=valuation_dict(estimate=250_000))
    assert "ASKING_ABOVE_VALUATION_BAND" in a.flags
    assert a.recommendation in {Recommendation.REFER, Recommendation.DECLINE}


def test_adapter_uses_avm_and_keeps_is_mock():
    store = InMemoryStore({"APP-0001": doc()})
    avm = StubAvm(estimate_minor=250_000)
    assert process_application(store, "APP-0001", avm) == "assessed"
    saved = store.docs["APP-0001"]
    assert saved["status"] == "AI_DELIBERATED"
    assert saved["aiAssessment"]["isMock"] is True
    assert saved["aiAssessment"]["valuation"]["valuationSource"] == "AVM"
    assert saved["aiAssessment"]["valuation"]["modelVersion"] == "avm-test"
    assert avm.calls == 1


def test_adapter_leaves_applied_when_avm_fails():
    store = InMemoryStore({"APP-0001": doc()})
    assert process_application(store, "APP-0001", BoomAvm()) == "valuation_failed"
    assert store.docs["APP-0001"]["status"] == "APPLIED"
    assert "aiAssessment" not in store.docs["APP-0001"]


def test_adapter_without_avm_stays_mock():
    store = InMemoryStore({"APP-0001": doc()})
    assert process_application(store, "APP-0001") == "assessed"
    saved = store.docs["APP-0001"]["aiAssessment"]
    assert saved["valuation"]["valuationSource"] == "MOCK"
    assert saved["isMock"] is True
