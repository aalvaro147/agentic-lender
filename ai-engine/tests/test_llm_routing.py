def test_committee_llm_telemetry_fallback_counts_and_sanitization():
    from datetime import datetime, timezone

    from al_ai_engine.committee_graph import run_committee_assessment
    from al_ai_engine.schemas import (
        AssessmentInput,
        BerRating,
        FinancialSpecs,
        PropertySpecs,
    )

    routing = RoutingConfig(
        agents={
            "valuation_reviewer": AgentRoute(
                primary="ollama_local",
                model="qwen2.5:7b",
                fallbacks=("cloud_primary", "deterministic"),
                fallback_models={"cloud_primary": "gpt-4o-mini"},
            ),
            "credit_committee": AgentRoute(
                primary="cloud_primary",
                model="gpt-4o-mini",
                fallbacks=("ollama_local", "deterministic"),
                fallback_models={"ollama_local": "qwen2.5:7b"},
            ),
            "memo_writer": AgentRoute(
                primary="cloud_secondary",
                model="claude-3-5-haiku-latest",
                fallbacks=("ollama_local", "deterministic"),
                fallback_models={"ollama_local": "qwen2.5:7b"},
            ),
        }
    )

    secret_key = "sk-test-super-secret-key-999"
    leaked_url = "https://internal-llm-gateway.example.invalid/v1/chat/completions"
    provider_config = ProviderConfig(
        openai_compat_api_key=secret_key,
        openai_compat_base_url=leaked_url,
        ollama_base_url="http://127.0.0.1:11434",
        timeout_seconds=1.0,
    )

    def fail_ollama(model: str, prompt: str, *, system_prompt: str | None = None) -> str:
        raise ProviderError(f"connection refused at {provider_config.ollama_base_url}")

    def fail_cloud(model: str, prompt: str, *, system_prompt: str | None = None) -> str:
        raise ProviderError(f"503 from {leaked_url} with key {secret_key}")

    payload = AssessmentInput(
        applicationId="APP-TELEMETRY-001",
        financialSpecs=FinancialSpecs(
            loanAmountMinorUnits=25_000_000,
            requestedTermMonths=300,
            netMonthlyIncomeMinorUnits=650_000,
            monthlyExpensesMinorUnits=180_000,
            existingMonthlyDebtMinorUnits=20_000,
        ),
        propertySpecs=PropertySpecs(
            askingPriceMinorUnits=32_000_000,
            berRating=BerRating.B2,
            county="Dublin",
        ),
    )

    assessment = run_committee_assessment(
        payload,
        now=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
        is_mock=True,
        routing=routing,
        provider_config=provider_config,
        callers={
            "ollama_local": fail_ollama,
            "cloud_primary": fail_cloud,
            "cloud_secondary": fail_cloud,
        },
    )

    assert set(assessment.llmTelemetry.keys()) == {
        "valuation_reviewer",
        "credit_committee",
        "memo_writer",
    }

    for agent_telemetry in assessment.llmTelemetry.values():
        assert agent_telemetry.provider == "deterministic"
        assert agent_telemetry.model == "rules-v1"
        assert agent_telemetry.fallbackUsed is True
        assert agent_telemetry.errorCount == 2

    serialized = assessment.model_dump_json()
    assert secret_key not in serialized
    assert leaked_url not in serialized
    assert "127.0.0.1:11434" not in serialized

from datetime import datetime, timezone
from al_ai_engine.committee_graph import run_committee_assessment
from al_ai_engine.llm_providers import ProviderConfig, ProviderError
from al_ai_engine.llm_routing import AgentRoute, RoutingConfig
from al_ai_engine.schemas import AssessmentInput, BerRating, FinancialSpecs, PropertySpecs


def test_committee_llm_telemetry_fallback_counts_and_sanitization():
    routing = RoutingConfig(
        agents={
            "valuation_reviewer": AgentRoute(
                primary="ollama_local",
                model="qwen2.5:7b",
                fallbacks=("cloud_primary", "deterministic"),
                fallback_models={"cloud_primary": "gpt-4o-mini"},
            ),
            "credit_committee": AgentRoute(
                primary="cloud_primary",
                model="gpt-4o-mini",
                fallbacks=("ollama_local", "deterministic"),
                fallback_models={"ollama_local": "qwen2.5:7b"},
            ),
            "memo_writer": AgentRoute(
                primary="cloud_secondary",
                model="claude-3-5-haiku-latest",
                fallbacks=("ollama_local", "deterministic"),
                fallback_models={"ollama_local": "qwen2.5:7b"},
            ),
        }
    )

    secret_key = "sk-test-super-secret-key-999"
    leaked_url = "https://internal-llm-gateway.example.invalid/v1/chat/completions"
    provider_config = ProviderConfig(
        openai_compat_api_key=secret_key,
        openai_compat_base_url=leaked_url,
        ollama_base_url="http://127.0.0.1:11434",
        timeout_seconds=1.0,
    )

    def fail_ollama(model: str, prompt: str, *, system_prompt: str | None = None) -> str:
        raise ProviderError(f"connection refused at {provider_config.ollama_base_url}")

    def fail_cloud(model: str, prompt: str, *, system_prompt: str | None = None) -> str:
        raise ProviderError(f"503 from {leaked_url} with key {secret_key}")

    payload = AssessmentInput(
        applicationId="APP-TELEMETRY-001",
        financialSpecs=FinancialSpecs(
            loanAmountMinorUnits=25_000_000,
            requestedTermMonths=300,
            netMonthlyIncomeMinorUnits=650_000,
            monthlyExpensesMinorUnits=180_000,
            existingMonthlyDebtMinorUnits=20_000,
        ),
        propertySpecs=PropertySpecs(
            askingPriceMinorUnits=32_000_000,
            berRating=BerRating.B2,
            county="Dublin",
        ),
    )

    assessment = run_committee_assessment(
        payload,
        now=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc),
        is_mock=True,
        routing=routing,
        provider_config=provider_config,
        callers={
            "ollama_local": fail_ollama,
            "cloud_primary": fail_cloud,
            "cloud_secondary": fail_cloud,
        },
    )

    assert set(assessment.llmTelemetry.keys()) == {
        "valuation_reviewer",
        "credit_committee",
        "memo_writer",
    }

    for agent_telemetry in assessment.llmTelemetry.values():
        assert agent_telemetry.provider == "deterministic"
        assert agent_telemetry.model == "rules-v1"
        assert agent_telemetry.fallbackUsed is True
        assert agent_telemetry.errorCount == 2

    serialized = assessment.model_dump_json()
    assert secret_key not in serialized
    assert leaked_url not in serialized
    assert "127.0.0.1:11434" not in serialized
