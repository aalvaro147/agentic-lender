from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field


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
    UNKNOWN = "UNKNOWN"


class Recommendation(str, Enum):
    APPROVE = "APPROVE"
    CONDITIONALLY_APPROVE = "CONDITIONALLY_APPROVE"
    REFER = "REFER"
    DECLINE = "DECLINE"


class FinancialSpecs(BaseModel):
    loanAmountMinorUnits: int = Field(gt=0)
    requestedTermMonths: int = Field(gt=0, le=480)
    netMonthlyIncomeMinorUnits: int = Field(gt=0)
    monthlyExpensesMinorUnits: int = Field(ge=0)
    existingMonthlyDebtMinorUnits: int = Field(ge=0, default=0)


class PropertySpecs(BaseModel):
    askingPriceMinorUnits: int = Field(gt=0)
    berRating: BerRating = BerRating.UNKNOWN
    county: str = Field(min_length=1, max_length=64)
    floorAreaSquareMetres: float | None = Field(default=None, gt=0)
    bedrooms: int | None = Field(default=None, ge=0, le=30)
    propertyType: str | None = Field(default=None, max_length=64)


class AssessmentInput(BaseModel):
    applicationId: str = Field(min_length=1)
    financialSpecs: FinancialSpecs
    propertySpecs: PropertySpecs


class ValuationSource(str, Enum):
    MOCK = "MOCK"
    AVM = "AVM"


class Valuation(BaseModel):
    estimatedValueMinorUnits: int
    currency: str = "EUR"
    modelVersion: str
    ltvBps: int
    valuationSource: ValuationSource = ValuationSource.MOCK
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
    baseAprBps: int
    aprBps: int
    monthlyRepaymentMinorUnits: int
    dtiBps: int
    netDisposableIncomeMinorUnits: int = 0
    disposableSurplusMinorUnits: int | None = None
    loanToIncomeMultiple: float | None = None
    stressTests: list[StressTest] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class MarketSource(BaseModel):
    title: str
    url: str


class MarketContext(BaseModel):
    centralBankRateSummary: str = ""
    mortgageBenchmarkSummary: str = ""
    sources: list[MarketSource] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class LlmAgentTelemetry(BaseModel):
    provider: str
    model: str
    fallbackUsed: bool = False
    errorCount: int = Field(default=0, ge=0)


class AiAssessment(BaseModel):
    recommendation: Recommendation
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    rationale: list[str] = Field(default_factory=list)
    creditMemo: str
    valuation: Valuation
    affordability: Affordability
    marketContext: MarketContext | None = None
    committeeTrace: list[str] = Field(default_factory=list)
    llmTelemetry: dict[str, LlmAgentTelemetry] = Field(default_factory=dict)
    flags: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    modelVersion: str
    createdAt: datetime
    isMock: bool = True


class AssessmentResponse(BaseModel):
    applicationId: str
    aiAssessment: AiAssessment
