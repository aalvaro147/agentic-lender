"""Test doubles shared across the suite.

Import from here, never from conftest: pytest loads conftest as a plugin and
its import name is not guaranteed to be stable.
"""
from al_ai_engine.avm import Valuation as AvmValuation


class StubAvm:
    """Deterministic stand-in for AvmModel; needs no model artefacts."""

    def __init__(self, estimate_minor=51_813_140, band_bps=2029, version="avm-0.2"):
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
    """Loads fine, fails at request time."""

    version = "avm-0.2"
    error_band_bps = 2029

    def predict(self, **features):
        from al_ai_engine.avm import AvmError

        raise AvmError("model exploded")


class FakeLoader:
    def __init__(self, model=None, error=None):
        self.model, self.error, self.calls = model, error, 0

    def __call__(self, model_dir, version):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.model


def make_payload(asking=35_000_000, loan=20_000_000):
    """Field names verified against a live 200 response."""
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