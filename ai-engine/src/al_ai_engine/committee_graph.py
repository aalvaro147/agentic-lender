"""LangGraph four-agent underwriting workflow.

All financial arithmetic runs deterministically in Python. Agents explain,
flag risk, incorporate market search context, recommend a decision, and write
an audit-ready credit memorandum labelled as a qualitative assessment for
human underwriter review.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, TypedDict

from .llm_providers import LlmCaller, ProviderConfig
from .llm_routing import CompletionResult, RoutingConfig, invoke_with_fallback
from .market_search import fetch_market_context
from .schemas import (
    Affordability,
    AiAssessment,
    AssessmentInput,
    BerRating,
    LlmAgentTelemetry,
    MarketContext,
    Recommendation,
    StressTest,
    Valuation,
)

MODEL_VERSION = "committee-langgraph-0.2"
BER_DISCOUNT_BANDS = {BerRating.A1, BerRating.A2, BerRating.A3}
BER_DISCOUNT_BPS = 25


@dataclass(frozen=True)
class AssessmentConfig:
    base_apr_bps: int = 350
    stress_increases_bps: tuple[int, ...] = (100, 200, 300)
    stress_pass_bps: int = 200
    max_loan_to_income: Decimal = Decimal("4.5")
    max_ltv_bps: int = 9000
    conditional_ltv_bps: int = 8000
    overvalued_tolerance_pct: int = 5
    mock_value_pct_of_asking: int = 97
    overvalued_advisory: bool = True


DEFAULT_CONFIG = AssessmentConfig()


class CommitteeState(TypedDict, total=False):
    input_data: AssessmentInput
    config: AssessmentConfig
    now: datetime
    supplied_valuation: dict[str, Any] | None
    llm_routing: RoutingConfig | None
    llm_provider_config: ProviderConfig | None
    llm_callers: dict[str, LlmCaller] | None
    llm_telemetry: dict[str, dict[str, Any]]
    valuation: Valuation
    affordability: Affordability
    market: MarketContext
    recommendation: Recommendation
    rationale: list[str]
    overvalued_flagged: bool
    affordability_note: str
    valuation_note: str
    market_note: str
    credit_memo: str
    warnings: list[str]
    trace: list[str]


def _opt_int(value: Any) -> int | None:
    return None if value is None else int(value)


def _eur(minor: int) -> str:
    return f"EUR {minor / 100:,.2f}"


def monthly_repayment(principal: int, apr_bps: int, months: int) -> int:
    if apr_bps == 0:
        pay = Decimal(principal) / Decimal(months)
    else:
        r = Decimal(apr_bps) / Decimal(10000) / Decimal(12)
        factor = (1 + r) ** months
        pay = Decimal(principal) * r * factor / (factor - 1)
    return int(pay.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def effective_apr_bps(base_bps: int, ber: BerRating) -> int:
    if ber in BER_DISCOUNT_BANDS:
        return max(0, base_bps - BER_DISCOUNT_BPS)
    return base_bps


def _record_llm_result(
    state: CommitteeState,
    agent: str,
    result: CompletionResult,
    warnings: list[str],
) -> dict[str, dict[str, Any]]:
    telemetry = dict(state.get("llm_telemetry") or {})
    telemetry[agent] = {
        "provider": result.provider,
        "model": result.model,
        "fallback_used": result.fallback_used,
        "errors": list(result.errors),
    }
    if result.fallback_used and result.errors:
        warnings.append(
            f"LLM_FALLBACK: {agent} used {result.provider} ({result.model})"
        )
    return telemetry


def _invoke_agent_narrative(
    state: CommitteeState,
    agent: str,
    prompt: str,
    system_prompt: str,
    deterministic_text: str,
    warnings: list[str],
) -> tuple[str, dict[str, dict[str, Any]]]:
    callers = state.get("llm_callers")
    if not callers:
        telemetry = dict(state.get("llm_telemetry") or {})
        telemetry[agent] = {
            "provider": "deterministic",
            "model": "rules-v1",
            "fallback_used": False,
            "errors": [],
        }
        return deterministic_text, telemetry

    result = invoke_with_fallback(
        agent,
        prompt,
        system_prompt=system_prompt,
        routing=state.get("llm_routing"),
        provider_config=state.get("llm_provider_config"),
        callers=callers,
        deterministic_fallback=lambda: deterministic_text,
    )
    telemetry = _record_llm_result(state, agent, result, warnings)
    return result.content, telemetry


def _valuation_agent(state: CommitteeState) -> CommitteeState:
    data = state["input_data"]
    cfg = state["config"]
    supplied = state.get("supplied_valuation")
    asking = data.propertySpecs.askingPriceMinorUnits
    warnings = list(state.get("warnings") or [])
    trace = list(state.get("trace") or [])

    if supplied is None:
        estimate = asking * cfg.mock_value_pct_of_asking // 100
        val_obj = Valuation(
            estimatedValueMinorUnits=estimate,
            modelVersion=MODEL_VERSION,
            ltvBps=0,
            valuationSource="MOCK",
            targetMeaning="Placeholder estimate when AVM valuation is not supplied.",
        )
        warnings.append("MOCK VALUATION: placeholder estimate, not a real valuation.")
    else:
        estimate = int(supplied["estimatedValueMinorUnits"])
        val_obj = Valuation(
            estimatedValueMinorUnits=estimate,
            currency=str(supplied.get("currency") or "EUR"),
            modelVersion=str(supplied.get("modelVersion") or MODEL_VERSION),
            ltvBps=0,
            valuationSource=str(supplied.get("valuationSource") or "AVM"),
            valueLowMinorUnits=_opt_int(supplied.get("valueLowMinorUnits")),
            valueHighMinorUnits=_opt_int(supplied.get("valueHighMinorUnits")),
            errorBandBps=_opt_int(supplied.get("errorBandBps")),
            errorBandMeaning=supplied.get("errorBandMeaning"),
            askingVsEstimateBps=_opt_int(supplied.get("askingVsEstimateBps")),
            overvaluedFlag=bool(supplied.get("overvaluedFlag", False)),
            targetMeaning=str(supplied.get("targetMeaning") or ""),
        )

    if estimate <= 0:
        raise ValueError("valuation estimate must be positive")

    basis = min(asking, estimate)
    ltv_bps = (data.financialSpecs.loanAmountMinorUnits * 10000 + basis // 2) // basis

    if val_obj.valueHighMinorUnits is not None:
        overvalued = asking > val_obj.valueHighMinorUnits
    else:
        overvalued = asking > int(estimate * (100 + cfg.overvalued_tolerance_pct) / 100)

    if overvalued:
        warnings.append(
            "VALUATION FLAG: Asking price exceeds valuation benchmark/band (overvalued collateral flagged)."
        )

    val_obj = val_obj.model_copy(
        update={"ltvBps": ltv_bps, "overvaluedFlag": overvalued}
    )
    deterministic_note = (
        f"Valuation Agent: estimated value {_eur(estimate)} vs asking {_eur(asking)}; "
        f"verified LTV {ltv_bps / 100:.2f}% on {_eur(basis)}; "
        f"overvalued flag={'YES' if overvalued else 'NO'}."
    )
    note, telemetry = _invoke_agent_narrative(
        state,
        "valuation_reviewer",
        deterministic_note,
        "Summarize the valuation and LTV findings concisely without altering numbers.",
        deterministic_note,
        warnings,
    )
    trace.append("ValuationAgent")
    return {
        **state,
        "valuation": val_obj,
        "overvalued_flagged": overvalued,
        "valuation_note": note,
        "llm_telemetry": telemetry,
        "warnings": warnings,
        "trace": trace,
    }


def _affordability_agent(state: CommitteeState) -> CommitteeState:
    data = state["input_data"]
    cfg = state["config"]
    fin, prop = data.financialSpecs, data.propertySpecs
    warnings = list(state.get("warnings") or [])
    trace = list(state.get("trace") or [])

    if prop.berRating == BerRating.UNKNOWN:
        warnings.append("BER rating unknown: no BER rate discount applied.")

    apr = effective_apr_bps(cfg.base_apr_bps, prop.berRating)
    term = fin.requestedTermMonths
    income = fin.netMonthlyIncomeMinorUnits
    fixed = fin.monthlyExpensesMinorUnits + fin.existingMonthlyDebtMinorUnits
    repay = monthly_repayment(fin.loanAmountMinorUnits, apr, term)
    surplus = income - fixed - repay
    dti_bps = (repay + fin.existingMonthlyDebtMinorUnits) * 10000 // income
    lti = (Decimal(fin.loanAmountMinorUnits) / Decimal(income * 12)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    stress_tests: list[StressTest] = []
    for inc in cfg.stress_increases_bps:
        s_apr = apr + inc
        s_pay = monthly_repayment(fin.loanAmountMinorUnits, s_apr, term)
        stress_tests.append(
            StressTest(
                rateIncreaseBps=inc,
                aprBps=s_apr,
                monthlyRepaymentMinorUnits=s_pay,
                disposableSurplusMinorUnits=income - fixed - s_pay,
            )
        )

    aff = Affordability(
        baseAprBps=cfg.base_apr_bps,
        aprBps=apr,
        monthlyRepaymentMinorUnits=repay,
        dtiBps=dti_bps,
        disposableSurplusMinorUnits=surplus,
        loanToIncomeMultiple=float(lti),
        stressTests=stress_tests,
        assumptions=[
            f"Base APR {cfg.base_apr_bps} bps before BER adjustment.",
            f"BER A1-A3 discount of {BER_DISCOUNT_BPS} bps applied.",
            "DTI = (new repayment + existing debt) / net monthly income.",
            "Surplus = net monthly income - monthly expenses - existing debt - monthly repayment.",
        ],
    )
    deterministic_note = (
        f"Affordability Agent: Python-calculated monthly repayment is {_eur(repay)} at "
        f"{apr / 100:.2f}% APR over {term} months, leaving {_eur(surplus)} monthly surplus "
        f"(DTI {dti_bps / 100:.2f}%, LTI {lti}x)."
    )
    note, telemetry = _invoke_agent_narrative(
        state,
        "credit_committee",
        deterministic_note,
        "Summarize affordability and stress-test results concisely without altering numbers.",
        deterministic_note,
        warnings,
    )
    trace.append("AffordabilityAgent")
    return {
        **state,
        "affordability": aff,
        "affordability_note": note,
        "llm_telemetry": telemetry,
        "warnings": warnings,
        "trace": trace,
    }


def _market_search_agent(state: CommitteeState) -> CommitteeState:
    warnings = list(state.get("warnings") or [])
    trace = list(state.get("trace") or [])
    market = fetch_market_context()
    warnings.extend(market.warnings)
    note = (
        f"Market Search Agent: {market.centralBankRateSummary} "
        f"{market.mortgageBenchmarkSummary} (sources: {len(market.sources)})."
    )
    trace.append("MarketSearchAgent")
    return {
        **state,
        "market": market,
        "market_note": note,
        "warnings": warnings,
        "trace": trace,
    }


def _strategist_agent(state: CommitteeState) -> CommitteeState:
    cfg = state["config"]
    aff = state["affordability"]
    val = state["valuation"]
    market = state["market"]
    data = state["input_data"]
    warnings = list(state.get("warnings") or [])
    trace = list(state.get("trace") or [])

    pass_test = next(
        (s for s in aff.stressTests if s.rateIncreaseBps == cfg.stress_pass_bps),
        aff.stressTests[-1] if aff.stressTests else None,
    )

    reasons: list[str] = []
    if aff.disposableSurplusMinorUnits < 0:
        reasons.append("negative monthly disposable surplus")
    if Decimal(str(aff.loanToIncomeMultiple)) > cfg.max_loan_to_income:
        reasons.append(f"loan-to-income {aff.loanToIncomeMultiple:.2f}x exceeds cap")
    if val.ltvBps > cfg.max_ltv_bps:
        reasons.append("LTV exceeds maximum policy threshold")

    conditions: list[str] = []
    if pass_test is not None and pass_test.disposableSurplusMinorUnits < 0:
        conditions.append(f"tight/negative surplus under +{cfg.stress_pass_bps} bps rate stress")
    if val.ltvBps > cfg.conditional_ltv_bps:
        conditions.append("LTV above conditional threshold")
    if val.overvaluedFlag and not cfg.overvalued_advisory:
        conditions.append("property flagged as overvalued")

    if reasons:
        rec = Recommendation.DECLINE
        rationale = reasons
    elif conditions:
        rec = Recommendation.CONDITIONALLY_APPROVE
        rationale = conditions
    else:
        rec = Recommendation.APPROVE
        rationale = ["affordability, LTV, and stress thresholds within policy bounds"]

    sources_text = "; ".join(f"{s.title} ({s.url})" for s in market.sources) or "None"
    deterministic_memo = (
        f"QUALITATIVE ASSESSMENT FOR HUMAN REVIEW ONLY — NOT A FINAL CREDIT DECISION.\n"
        f"Application: {data.applicationId} | Recommended Stance: {rec.value}\n"
        f"Rationale: {'; '.join(rationale)}.\n"
        f"{state['affordability_note']}\n"
        f"{state['valuation_note']}\n"
        f"{state['market_note']}\n"
        f"Sources: {sources_text}."
    )
    memo, telemetry = _invoke_agent_narrative(
        state,
        "memo_writer",
        deterministic_memo,
        "Polish the credit memorandum for human underwriter review while preserving the stance and warnings.",
        deterministic_memo,
        warnings,
    )
    trace.append("StrategistAgent")
    return {
        **state,
        "recommendation": rec,
        "rationale": rationale,
        "credit_memo": memo,
        "llm_telemetry": telemetry,
        "warnings": warnings,
        "trace": trace,
    }


def _run_linear_workflow(initial_state: CommitteeState) -> CommitteeState:
    s1 = _valuation_agent(initial_state)
    s2 = _affordability_agent(s1)
    s3 = _market_search_agent(s2)
    return _strategist_agent(s3)


def _build_compiled_graph():
    try:
        from langgraph.graph import END, START, StateGraph
    except ImportError:
        return None

    graph = StateGraph(CommitteeState)
    graph.add_node("valuation_agent", _valuation_agent)
    graph.add_node("affordability_agent", _affordability_agent)
    graph.add_node("market_search_agent", _market_search_agent)
    graph.add_node("strategist_agent", _strategist_agent)

    graph.add_edge(START, "valuation_agent")
    graph.add_edge("valuation_agent", "affordability_agent")
    graph.add_edge("affordability_agent", "market_search_agent")
    graph.add_edge("market_search_agent", "strategist_agent")
    graph.add_edge("strategist_agent", END)
    return graph.compile()


_COMPILED_GRAPH = _build_compiled_graph()


def run_committee_assessment(
    data: AssessmentInput,
    cfg: AssessmentConfig = DEFAULT_CONFIG,
    now: datetime | None = None,
    *,
    valuation: dict[str, Any] | None = None,
    is_mock: bool = False,
    routing: RoutingConfig | None = None,
    provider_config: ProviderConfig | None = None,
    callers: dict[str, LlmCaller] | None = None,
) -> AiAssessment:
    initial: CommitteeState = {
        "input_data": data,
        "config": cfg,
        "now": now or datetime.now(timezone.utc),
        "supplied_valuation": valuation,
        "llm_routing": routing,
        "llm_provider_config": provider_config,
        "llm_callers": callers,
        "llm_telemetry": {},
        "warnings": [],
        "trace": [],
    }
    final_state = (
        _COMPILED_GRAPH.invoke(initial)
        if _COMPILED_GRAPH is not None
        else _run_linear_workflow(initial)
    )
    raw_telemetry = final_state.get("llm_telemetry") or {}
    telemetry_models = {
        agent: LlmAgentTelemetry(
            provider=str(entry.get("provider", "deterministic")),
            model=str(entry.get("model", "rules-v1")),
            fallbackUsed=bool(entry.get("fallback_used", False)),
            errorCount=len(entry.get("errors") or ()),
        )
        for agent, entry in raw_telemetry.items()
        if isinstance(entry, dict)
    }
    return AiAssessment(
        recommendation=final_state["recommendation"],
        createdAt=initial["now"],
        isMock=is_mock,
        modelVersion=final_state["valuation"].modelVersion,
        valuation=final_state["valuation"],
        affordability=final_state["affordability"],
        creditMemo=final_state["credit_memo"],
        warnings=final_state["warnings"],
        marketContext=final_state["market"],
        committeeTrace=final_state["trace"],
        llmTelemetry=telemetry_models,
    )
