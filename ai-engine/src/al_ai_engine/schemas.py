"""AL-AI schemas aligned with the AL-Core Firestore contract.

Amounts are integer minor units (cents), rates are basis points and terms are
months. Identity fields (borrowerId, brokerId, names) are deliberately absent:
the engine never reads them. The Firestore document ID is the application ID.
"""
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


class Recommendation(str, Enum):
    APPROVE = "APPROVE"
    CONDITIONALLY_APPROVE = "CONDITIONALLY_APPROVE"
    DECLINE = "DECLINE"


class BerRating(str, Enum):
    A1 = "A1"
    A2 = "A2"
    A3 = "A3"
    B1 = "B1"
    B2 = "B2"
    B3 = "B3"
    C1 = "C1"
    C2 = "C2"
    C3 = "C3"
    D1 = "D1"
    D2 = "D2"
    E1 = "E1"
    E2 = "E2"
    F = "F"
    G = "G"
    UNKNOWN = "UNKNOWN"


def _copy_alias(data: dict[str, Any], target: str, aliases: list[str]) -> None:
    if target in data:
        return
    for alias in aliases:
        if alias in data:
            data[target] = data[alias]
            return


# ---- Input (read from applications/{applicationId}) ----
class FinancialSpecs(BaseModel):
    """Required inputs. Missing values are validation errors, never zero."""

    model_config = ConfigDict(extra="ignore")

    loanAmountMinorUnits: int = Field(gt=0)
    requestedTermMonths: int = Field(ge=12, le=480)
    netMonthlyIncomeMinorUnits: int = Field(gt=0)
    monthlyExpensesMinorUnits: int = Field(ge=0)
    existingMonthlyDebtMinorUnits: int = Field(ge=0)

    @model_validator(mode="before")
    @classmethod
    def _normalize_aliases(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        _copy_alias(normalized, "loanAmountMinorUnits", ["loan_amount_minor_units", "requestedLoanMinorUnits"])
        _copy_alias(normalized, "requestedTermMonths", ["requested_term_months", "termMonths"])
        if "requestedTermMonths" not in normalized and normalized.get("requestedTermYears") is not None:
            normalized["requestedTermMonths"] = int(normalized["requestedTermYears"]) * 12
        _copy_alias(normalized, "netMonthlyIncomeMinorUnits", ["net_monthly_income_minor_units", "monthlyNetIncomeMinorUnits"])
        _copy_alias(normalized, "monthlyExpensesMinorUnits", ["monthly_expenses_minor_units"])
        _copy_alias(normalized, "existingMonthlyDebtMinorUnits", ["existing_monthly_debt_minor_units", "monthlyDebtMinorUnits"])
        return normalized


class PropertySpecs(BaseModel):
    model_config = ConfigDict(extra="ignore")

    askingPriceMinorUnits: int = Field(gt=0)
    berRating: BerRating = BerRating.UNKNOWN
    county: str = Field(min_length=1)
    propertyType: str | None = None
    floorAreaSqM: float | None = Field(default=None, gt=0)
    bedrooms: int | None = Field(default=None, ge=0)

    @model_validator(mode="before")
    @classmethod
    def _normalize_aliases(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        _copy_alias(normalized, "askingPriceMinorUnits", ["asking_price_minor_units", "propertyValueMinorUnits"])
        _copy_alias(normalized, "berRating", ["ber_rating", "ber"])
        if "berRating" not in normalized or normalized["berRating"] is None:
            normalized["berRating"] = BerRating.UNKNOWN
        elif isinstance(normalized["berRating"], str):
            normalized["berRating"] = normalized["berRating"].strip().upper()
        _copy_alias(normalized, "county", ["region"])
        if isinstance(normalized.get("county"), str):
            normalized["county"] = normalized["county"].strip()
        _copy_alias(normalized, "propertyType", ["property_type"])
        _copy_alias(normalized, "floorAreaSqM", ["floor_area_sqm", "floorAreaSquareMetres"])
        return normalized


class AssessmentInput(BaseModel):
    """applicationId is a pass-through key and is never analysed."""

    model_config = ConfigDict(extra="ignore")

    applicationId: str = Field(min_length=1)
    financialSpecs: FinancialSpecs
    propertySpecs: PropertySpecs


# ---- Output (written to aiAssessment) ----
class Valuation(BaseModel):
    estimatedValueMinorUnits: int
    currency: str = "EUR"
    modelVersion: str
    ltvBps: int
    valuationSource: str = "MOCK"          # "AVM" | "MOCK"
    valueLowMinorUnits: int | None = None
    valueHighMinorUnits: int | None = None
    errorBandBps: int | None = None
    errorBandMeaning: str | None = None
    askingVsEstimateBps: int | None = None
    overvaluedFlag: bool = False
    targetMeaning: str | None = None


class StressTest(BaseModel):
    rateIncreaseBps: int
    aprBps: int
    monthlyRepaymentMinorUnits: int
    disposableSurplusMinorUnits: int


class Affordability(BaseModel):
    baseAprBps: int | None = None
    aprBps: int
    monthlyRepaymentMinorUnits: int
    dtiBps: int
    disposableSurplusMinorUnits: int
    loanToIncomeMultiple: float
    stressTests: list[StressTest]
    assumptions: list[str]


class MarketSource(BaseModel):
    title: str
    url: str
    summary: str


class MarketContext(BaseModel):
    centralBankRateSummary: str
    mortgageBenchmarkSummary: str
    sources: list[MarketSource] = Field(default_factory=list)
    usedFallback: bool = False
    warnings: list[str] = Field(default_factory=list)


class AiAssessment(BaseModel):
    recommendation: Recommendation
    createdAt: datetime
    isMock: bool = True
    modelVersion: str
    valuation: Valuation
    affordability: Affordability
    creditMemo: str
    warnings: list[str] = Field(default_factory=list)
    marketContext: MarketContext | None = None
    committeeTrace: list[str] = Field(default_factory=list)


class AssessmentResponse(BaseModel):
    """REST test-harness response only; Firestore stores aiAssessment directly."""

    applicationId: str
    aiAssessment: AiAssessment
    valuationSource: str | None = None
    modelVersion: str | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def assessment(self) -> AiAssessment:
        return self.aiAssessment