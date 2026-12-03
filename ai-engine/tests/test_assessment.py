from fastapi.testclient import TestClient

from al_ai_engine.main import app

client = TestClient(app)
URL = "/v1/assess-application"


def payload():
    return {
        "applicationId": "APP-0001",
        "financialSpecs": {
            "loanAmountMinorUnits": 28_000_000,
            "requestedTermMonths": 300,
            "netMonthlyIncomeMinorUnits": 650_000,
            "monthlyExpensesMinorUnits": 180_000,
            "existingMonthlyDebtMinorUnits": 20_000,
        },
        "propertySpecs": {
            "askingPriceMinorUnits": 35_000_000,
            "berRating": "B2",
            "county": "Dublin",
        },
    }


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_assessment_passes_through_application_id():
    r = client.post(URL, json=payload())
    assert r.status_code == 200
    body = r.json()
    assert body["applicationId"] == "APP-0001"
    a = body["aiAssessment"]
    assert a["isMock"] is True
    assert len(a["affordability"]["stressTests"]) == 3


def test_invalid_term_rejected():
    p = payload()
    p["financialSpecs"]["requestedTermMonths"] = -5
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