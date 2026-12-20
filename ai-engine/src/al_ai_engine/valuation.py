"""AVM prediction -> contract `valuation` dict (integer minor units, bps).

Shared by the REST routes and the Firestore adapter so both paths produce
identical valuations. LTV basis is the lower of asking price and estimate.
"""
from .avm import AvmModel, features_from_property_specs
from .schemas import Valuation, ValuationSource

ASKING_KEY = "askingPriceMinorUnits"   # lives in propertySpecs
LOAN_KEY = "loanAmountMinorUnits"      # lives in financialSpecs
TARGET_MEANING = "Daft.ie asking-price model, not a professional valuation"


def round_div(numerator: int, denominator: int) -> int:
    """Integer division rounded half up, sign-safe."""
    if denominator == 0:
        raise ZeroDivisionError("denominator is zero")
    if numerator >= 0:
        return (numerator + denominator // 2) // denominator
    return -((-numerator + denominator // 2) // denominator)


def build_valuation(avm: AvmModel, application: dict) -> dict:
    """application: dict with propertySpecs and financialSpecs (contract names)."""
    prop = application["propertySpecs"]
    fin = application["financialSpecs"]
    v = avm.predict(**features_from_property_specs(prop))
    asking, loan = int(prop[ASKING_KEY]), int(fin[LOAN_KEY])
    basis = min(asking, v.estimate_minor)
    return Valuation(
        modelVersion=v.model_version,
        estimatedValueMinorUnits=v.estimate_minor,
        valueLowMinorUnits=v.low_minor,
        valueHighMinorUnits=v.high_minor,
        errorBandBps=v.error_band_bps,
        targetMeaning=TARGET_MEANING,
        askingVsEstimateBps=round_div((asking - v.estimate_minor) * 10_000, v.estimate_minor),
        ltvBps=round_div(loan * 10_000, basis),
        valuationSource=ValuationSource.AVM,
        overvaluedFlag=asking > v.high_minor,
    ).model_dump(mode="json")
