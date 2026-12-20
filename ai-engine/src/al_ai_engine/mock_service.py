"""Deterministic assessment service for mortgage applications."""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .schemas import (
    Affordability,
    AiAssessment,
    AssessmentInput,
    BerRating,
    Recommendation,
    Valuation,
    ValuationSource,
)

MODEL_VERSION = "mock-0.2"

GREEN_BER_DISCOUNT_BPS = 25
GREEN_BERS = {BerRating.A1, BerRating.A2, BerRating.A3, BerRating.B1, BerRating.B2}


@dataclass(frozen=True)
class AssessmentConfig:
    base_apr_bps: int = 350
    max_dti_bps: int = 4000
    conditional_dti_bps: int = 3500
    max_ltv_bps: int = 9000
    conditional_ltv_bps: int = 8000
    overvalued_tolerance_pct: int = 5
    mock_value_pct_of_asking: int = 97
    overvalued_advisory: bool = True


DEFAULT_CONFIG = AssessmentConfig()


def _opt_int(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


def _round_div_signed(numerator: int, denominator: int) -> int:
    if denominator == 0:
        raise ZeroDivisionError("denominator is zero")
    if numerator >= 0:
        return (numerator + denominator // 2) // denominator
    return -((-numerator + denominator // 2) // denominator)


def _monthly_repayment_minor_units(principal_minor: int, apr_bps: int, term_months: int) -> int:
    monthly_rate = (apr_bps / 10_000) / 12
    if monthly_rate == 0:
        return round(principal_minor / term_months)
    factor = (1 + monthly_rate) ** term_months
    payment = principal_minor * (monthly_rate * factor) / (factor - 1)
    return round(payment)


def assess(
    data: AssessmentInput,
    cfg: AssessmentConfig = DEFAULT_CONFIG,
    now: datetime | None = None,
    *,
    valuation: dict[str, Any] | None = None,
) -> AiAssessment:
    fin, prop = data.financialSpecs, data.propertySpecs
    asking = prop.askingPriceMinorUnits
    warnings: list[str] = []

    if valuation is None:
        estimate = max(1, asking * cfg.mock_value_pct_of_asking // 100)
        value_low = None
        value_high = None
        error_band_bps = None
        error_band_meaning = None
        asking_vs_estimate = _round_div_signed((asking - estimate) * 10_000, estimate)
        valuation_version = MODEL_VERSION
        valuation_source = ValuationSource.MOCK
        target_meaning = "Mock estimate: percentage of asking price."
        warnings.append("MOCK VALUATION: placeholder estimate, not a real valuation.")
    else:
        estimate = int(valuation["estimatedValueMinorUnits"])
        value_low = _opt_int(valuation.get("valueLowMinorUnits"))
        value_high = _opt_int(valuation.get("valueHighMinorUnits"))
        error_band_bps = _opt_int(valuation.get("errorBandBps"))
        error_band_meaning = valuation.get("errorBandMeaning")
        raw_ask_vs_est = valuation.get("askingVsEstimateBps")
        asking_vs_estimate = (
            _opt_int(raw_ask_vs_est)
            if raw_ask_vs_est is not None
            else _round_div_signed((asking - estimate) * 10_000, estimate)
        )
        valuation_version = str(valuation.get("modelVersion") or MODEL_VERSION)
        raw_source = valuation.get("valuationSource") or ValuationSource.AVM.value
        valuation_source = (
            raw_source if isinstance(raw_source, ValuationSource) else ValuationSource(str(raw_source))
        )
        target_meaning = str(valuation.get("targetMeaning") or "")

    if estimate <= 0:
        raise ValueError("valuation estimate must be positive")

    warnings.append(
        "MOCK COMMITTEE: recommendation and credit memo are placeholder rules, "
        "not an underwriting decision."
    )

    basis = min(asking, estimate)
    ltv_bps = (fin.loanAmountMinorUnits * 10_000 + basis // 2) // basis

    if value_high is not None:
        overvalued = asking > value_high
    else:
        overvalued = asking > estimate * (100 + cfg.overvalued_tolerance_pct) // 100
    if overvalued:
        warnings.append(
            "Asking price is above the valuation error band: advisory flag only, "
            "it does not change the recommendation."
        )
    if prop.berRating == BerRating.UNKNOWN:
        warnings.append("BER rating unknown: no BER rate discount applied.")

    discount = GREEN_BER_DISCOUNT_BPS if prop.berRating in GREEN_BERS else 0
    apr = max(0, cfg.base_apr_bps - discount)

    repay = _monthly_repayment_minor_units(
        fin.loanAmountMinorUnits, apr, fin.requestedTermMonths
    )
    total_debt_service = repay + fin.existingMonthlyDebtMinorUnits
    dti_bps = (total_debt_service * 10_000 + fin.netMonthlyIncomeMinorUnits // 2) // fin.netMonthlyIncomeMinorUnits
    net_disposable = (
        fin.netMonthlyIncomeMinorUnits
        - fin.monthlyExpensesMinorUnits
        - total_debt_service
    )

    flags: list[str] = []
    if ltv_bps > cfg.max_ltv_bps:
        flags.append("HIGH_LTV")
    elif ltv_bps > cfg.conditional_ltv_bps:
        flags.append("ELEVATED_LTV")

    if dti_bps > cfg.max_dti_bps:
        flags.append("HIGH_DTI")
    elif dti_bps > cfg.conditional_dti_bps:
        flags.append("ELEVATED_DTI")

    if net_disposable < 0:
        flags.append("NEGATIVE_DISPOSABLE_INCOME")

    if overvalued:
        flags.append("ASKING_ABOVE_VALUATION_BAND")

    blocking_flags = [
        f
        for f in flags
        if not (f == "ASKING_ABOVE_VALUATION_BAND" and cfg.overvalued_advisory)
    ]
    if "HIGH_LTV" in flags or "HIGH_DTI" in flags or "NEGATIVE_DISPOSABLE_INCOME" in flags:
        rec = Recommendation.DECLINE
        confidence = 0.85
    elif blocking_flags:
        rec = Recommendation.REFER
        confidence = 0.65
    else:
        rec = Recommendation.APPROVE
        confidence = 0.8

    rationale = [
        f"LTV {ltv_bps / 100:.2f}% on lower of asking price and valuation estimate.",
        f"DTI {dti_bps / 100:.2f}% including existing debt commitments.",
        f"Estimated monthly repayment {repay} minor units at {apr / 100:.2f}% APR.",
        f"Net disposable income {net_disposable} minor units per month.",
    ]
    credit_memo = (
        f"Application {data.applicationId} in {prop.county} (BER {prop.berRating.value}): "
        f"preliminary {rec.value} with {len(flags)} flag(s); requires human underwriter review."
    )

    return AiAssessment(
        recommendation=rec,
        confidence=confidence,
        rationale=rationale,
        creditMemo=credit_memo,
        createdAt=now or datetime.now(timezone.utc),
        modelVersion=MODEL_VERSION,
        isMock=True,
        valuation=Valuation(
            estimatedValueMinorUnits=estimate,
            modelVersion=valuation_version,
            ltvBps=ltv_bps,
            valuationSource=valuation_source,
            valueLowMinorUnits=value_low,
            valueHighMinorUnits=value_high,
            errorBandBps=error_band_bps,
            errorBandMeaning=error_band_meaning,
            askingVsEstimateBps=asking_vs_estimate,
            overvaluedFlag=overvalued,
            targetMeaning=target_meaning or None,
        ),
        affordability=Affordability(
            baseAprBps=cfg.base_apr_bps,
            aprBps=apr,
            monthlyRepaymentMinorUnits=repay,
            dtiBps=dti_bps,
            netDisposableIncomeMinorUnits=net_disposable,
        ),
        flags=flags,
        warnings=warnings,
    )
