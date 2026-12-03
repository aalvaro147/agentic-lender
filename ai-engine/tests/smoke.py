import sys
import httpx

BASE = "http://127.0.0.1:8000"
c = httpx.Client(base_url=BASE, timeout=10)
fails = []


def check(name, cond, detail=""):
    print(("PASS  " if cond else "FAIL  ") + name + ("" if cond else f"   -> {detail}"))
    if not cond:
        fails.append(name)


def payload(app_id, loan, ber="B2", asking=35_000_000, income=650_000):
    return {
        "applicationId": app_id,
        "financialSpecs": {
            "loanAmountMinorUnits": loan,
            "requestedTermMonths": 300,
            "netMonthlyIncomeMinorUnits": income,
            "monthlyExpensesMinorUnits": 180_000,
            "existingMonthlyDebtMinorUnits": 20_000,
        },
        "propertySpecs": {
            "askingPriceMinorUnits": asking,
            "berRating": ber,
            "county": "Dublin",
            "propertyType": "Semi-D",
            "floorAreaSqM": 110.0,
            "bedrooms": 3,
        },
    }


h = c.get("/health").json()
check("health status ok", h.get("status") == "ok", h)
print("      avmLoaded =", h.get("avmLoaded"), "| source =", h.get("valuationSource"))

r = c.post("/v1/assess-application", json=payload("APP-0001", 20_000_000))
check("approve returns 200", r.status_code == 200, r.status_code)
a = r.json()["aiAssessment"]
check("approve recommendation", a["recommendation"] == "APPROVE", a["recommendation"])
check("mock estimate 97% of asking", a["valuation"]["estimatedValueMinorUnits"] == 33_950_000, a["valuation"])
check("ltv 5891 bps", a["valuation"]["ltvBps"] == 5891, a["valuation"]["ltvBps"])
check("apr 350 bps", a["affordability"]["aprBps"] == 350, a["affordability"]["aprBps"])
check("repayment 100125", a["affordability"]["monthlyRepaymentMinorUnits"] == 100_125, a["affordability"])
check("surplus 349875", a["affordability"]["disposableSurplusMinorUnits"] == 349_875, a["affordability"])
check("dti 1848 bps", a["affordability"]["dtiBps"] == 1848, a["affordability"]["dtiBps"])
check("lti 2.56", a["affordability"]["loanToIncomeMultiple"] == 2.56, a["affordability"])
check("three stress tests", len(a["affordability"]["stressTests"]) == 3, a["affordability"])
check("isMock true", a["isMock"] is True, a["isMock"])

a2 = c.post("/v1/assess-application", json=payload("APP-A2", 20_000_000, ber="A2")).json()["aiAssessment"]
check("A2 apr 325 bps", a2["affordability"]["aprBps"] == 325, a2["affordability"]["aprBps"])
check("A2 repayment 97463", a2["affordability"]["monthlyRepaymentMinorUnits"] == 97_463, a2["affordability"])

a3 = c.post("/v1/assess-application", json=payload("APP-0002", 30_000_000)).json()["aiAssessment"]
check("conditional on ltv", a3["recommendation"] == "CONDITIONALLY_APPROVE", a3["recommendation"])
check("ltv 8837 bps", a3["valuation"]["ltvBps"] == 8837, a3["valuation"]["ltvBps"])

a4 = c.post("/v1/assess-application", json=payload("APP-0003", 40_000_000)).json()["aiAssessment"]
check("decline on lti and ltv", a4["recommendation"] == "DECLINE", a4["recommendation"])
check("ltv 11782 bps", a4["valuation"]["ltvBps"] == 11782, a4["valuation"]["ltvBps"])
check("lti 5.13", a4["affordability"]["loanToIncomeMultiple"] == 5.13, a4["affordability"])

bad = payload("APP-BAD1", 0)
check("zero loan rejected", c.post("/v1/assess-application", json=bad).status_code == 422)
bad = payload("APP-BAD2", 20_000_000)
bad["financialSpecs"]["requestedTermMonths"] = 6
check("short term rejected", c.post("/v1/assess-application", json=bad).status_code == 422)
bad = payload("APP-BAD3", 20_000_000)
bad["propertySpecs"]["county"] = ""
check("empty county rejected", c.post("/v1/assess-application", json=bad).status_code == 422)
bad = payload("APP-BAD4", 20_000_000)
bad["propertySpecs"]["berRating"] = "Z9"
check("bad BER rejected", c.post("/v1/assess-application", json=bad).status_code == 422)

legacy = c.post("/api/v1/assess-application", json=payload("APP-0001", 20_000_000))
check("legacy path 200", legacy.status_code == 200, legacy.status_code)
check("legacy body matches", legacy.json()["aiAssessment"]["valuation"]["ltvBps"] == 5891)

print()
print(f"{len(fails)} failed" if fails else "all checks passed")
sys.exit(1 if fails else 0)