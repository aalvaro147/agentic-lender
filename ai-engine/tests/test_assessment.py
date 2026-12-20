from fastapi.testclient import TestClient

from al_ai_engine.main import app

client = TestClient(app)
URL = "/v1/assess-application"


def payload() -> dict:
    return {
        "applicationId": "APP-TEST-1",
        "financialSpecs": {
            "loanAmountMinorUnits": 28000000,
            "requestedTermMonths": 300,
            "netMonthlyIncomeMinorUnits": 650000,
            "monthlyExpensesMinorUnits": 180000,
            "existingMonthlyDebtMinorUnits": 20000,
        },
        "propertySpecs": {
            "askingPriceMinorUnits": 35000000,
            "berRating": "B2",
            "county": "Dublin",
        },
    }


def test_assess_application_returns_200():
    r = client.post(URL, json=payload())
    assert r.status_code == 200
    body = r.json()
    assert body["applicationId"] == "APP-TEST-1"
    assert body["aiAssessment"]["isMock"] is True
    assert body["aiAssessment"]["recommendation"] in {"APPROVE", "REFER", "DECLINE"}


def test_invalid_term_rejected():
    p = payload()
    p["financialSpecs"]["requestedTermMonths"] = 600
    assert client.post(URL, json=p).status_code == 422


def test_missing_income_is_rejected_not_zeroed():
    p = payload()
    p["financialSpecs"]["netMonthlyIncomeMinorUnits"] = None
    assert client.post(URL, json=p).status_code == 422


def test_green_ber_exposes_pre_discount_base_apr_and_floor_area_alias():
    p = payload()
    p["propertySpecs"]["berRating"] = "A2"
    p["propertySpecs"]["floorAreaSquareMetres"] = 120.5
    r = client.post(URL, json=p)
    assert r.status_code == 200
    aff = r.json()["aiAssessment"]["affordability"]
    assert aff["baseAprBps"] == 350
    assert aff["aprBps"] == 325
