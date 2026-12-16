import json
from copy import deepcopy
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads(
    (ROOT / "firebase/schemas/applications.schema.json").read_text(encoding="utf-8")
)
APPLICATIONS = json.loads(
    (ROOT.parent / "web/src/mocks/applications.json").read_text(encoding="utf-8")
)
AI_FINANCIAL_FIELDS = (
    "loanAmountMinorUnits",
    "netMonthlyIncomeMinorUnits",
    "monthlyExpensesMinorUnits",
    "existingMonthlyDebtMinorUnits",
)


@pytest.fixture
def validator():
    Draft202012Validator.check_schema(SCHEMA)
    return Draft202012Validator(SCHEMA)


def test_application_examples_match_core_schema(validator):
    for application in APPLICATIONS:
        errors = list(validator.iter_errors(application))
        assert not errors, f"{application['applicationId']}: {errors}"


@pytest.mark.parametrize("field", AI_FINANCIAL_FIELDS)
def test_applied_application_requires_each_ai_financial_input(validator, field):
    application = deepcopy(
        next(
            application
            for application in APPLICATIONS
            if application["status"] == "APPLIED"
        )
    )
    del application["financialSpecs"][field]

    assert not validator.is_valid(application)


@pytest.mark.parametrize("term_months", [11, 481])
def test_applied_term_matches_ai_supported_range(validator, term_months):
    application = deepcopy(
        next(
            application
            for application in APPLICATIONS
            if application["status"] == "APPLIED"
        )
    )
    application["financialSpecs"]["requestedTermMonths"] = term_months

    assert not validator.is_valid(application)


def test_legacy_assessed_application_does_not_require_new_ai_inputs(validator):
    application = next(
        application
        for application in APPLICATIONS
        if application["status"] == "AI_DELIBERATED"
    )

    assert not any(
        field in application["financialSpecs"] for field in AI_FINANCIAL_FIELDS
    )
    assert validator.is_valid(application)
