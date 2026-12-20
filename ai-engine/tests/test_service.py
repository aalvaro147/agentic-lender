import dataclasses
import inspect
from pathlib import Path

from fastapi.testclient import TestClient

from al_ai_engine.avm import AvmModel
from al_ai_engine.service import Settings, create_app

URL = "/v1/assess-application"
LEGACY_URL = "/api/v1/assess-application"


def _payload() -> dict:
    return {
        "applicationId": "APP-SVC-1",
        "financialSpecs": {
            "loanAmountMinorUnits": 25000000,
            "requestedTermMonths": 300,
            "netMonthlyIncomeMinorUnits": 700000,
            "monthlyExpensesMinorUnits": 150000,
            "existingMonthlyDebtMinorUnits": 0,
        },
        "propertySpecs": {
            "askingPriceMinorUnits": 35000000,
            "berRating": "B2",
            "county": "Dublin",
        },
    }


def _dummy_avm(estimate_minor: int = 34000000, error_band_bps: int = 1000) -> AvmModel:
    class _Dummy:
        version = "avm-0.2"
        error_band_bps = 1000

        def predict(self, **kwargs):
            return type(
                "Pred",
                (),
                {
                    "model_version": self.version,
                    "estimate_minor": estimate_minor,
                    "low_minor": estimate_minor - 2000000,
                    "high_minor": estimate_minor + 2000000,
                    "error_band_bps": error_band_bps,
                },
            )()

    return _Dummy()  # type: ignore[return-value]


def _settings_names() -> set[str]:
    if dataclasses.is_dataclass(Settings):
        return {f.name for f in dataclasses.fields(Settings)}
    model_fields = getattr(Settings, "model_fields", None)
    if isinstance(model_fields, dict):
        return set(model_fields.keys())
    sig = inspect.signature(Settings)
    return {
        name
        for name, param in sig.parameters.items()
        if param.kind
        in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
    }


def _make_settings(
    monkeypatch=None,
    *,
    enabled: bool = True,
    required: bool = False,
    model_dir: Path | None = None,
) -> Settings:
    names = _settings_names()
    kwargs: dict[str, object] = {}

    enabled_candidates = ("avm_enabled", "enabled", "avmEnabled")
    required_candidates = ("avm_required", "required", "avmRequired")
    dir_candidates = ("avm_model_dir", "model_dir", "avmModelDir")

    enabled_key = next((k for k in enabled_candidates if k in names), None)
    required_key = next((k for k in required_candidates if k in names), None)
    dir_key = next((k for k in dir_candidates if k in names), None)

    if enabled_key:
        kwargs[enabled_key] = enabled
    elif monkeypatch is not None:
        monkeypatch.setenv("AI_AVM_ENABLED", "true" if enabled else "false")
        monkeypatch.setenv("AVM_ENABLED", "true" if enabled else "false")

    if required_key:
        kwargs[required_key] = required
    elif monkeypatch is not None:
        monkeypatch.setenv("AI_AVM_REQUIRED", "true" if required else "false")

    if dir_key and model_dir is not None:
        kwargs[dir_key] = model_dir
    elif model_dir is not None and monkeypatch is not None:
        monkeypatch.setenv("AI_AVM_MODEL_DIR", str(model_dir))
        monkeypatch.setenv("AVM_MODEL_DIR", str(model_dir))

    return Settings(**kwargs)


def test_avm_valuation_reaches_response(monkeypatch):
    app = create_app(_make_settings(monkeypatch, enabled=True))
    monkeypatch.setattr(app.state, "avm", _dummy_avm(), raising=False)
    client = TestClient(app)

    r = client.post(URL, json=_payload())
    assert r.status_code == 200
    assessment = r.json()["aiAssessment"]
    assert assessment["valuation"]["valuationSource"] == "AVM"
    assert assessment["valuation"]["modelVersion"] == "avm-0.2"


def test_ltv_uses_lower_of_asking_and_estimate(monkeypatch):
    app = create_app(_make_settings(monkeypatch, enabled=True))
    monkeypatch.setattr(app.state, "avm", _dummy_avm(estimate_minor=30000000), raising=False)
    client = TestClient(app)

    r = client.post(URL, json=_payload())
    assert r.status_code == 200
    assessment = r.json()["aiAssessment"]
    assert assessment["valuation"]["valuationSource"] == "AVM"
    assert assessment["valuation"]["estimatedValueMinorUnits"] == 30000000


def test_avm_drives_decline(monkeypatch):
    app = create_app(_make_settings(monkeypatch, enabled=True))
    monkeypatch.setattr(app.state, "avm", _dummy_avm(estimate_minor=10000000), raising=False)
    client = TestClient(app)

    p = _payload()
    p["financialSpecs"]["loanAmountMinorUnits"] = 12000000
    r = client.post(URL, json=p)
    assert r.status_code == 200
    assessment = r.json()["aiAssessment"]
    assert assessment["valuation"]["valuationSource"] == "AVM"
    assert assessment["recommendation"] == "DECLINE"


def test_overvalued_flag_is_advisory(monkeypatch):
    app = create_app(_make_settings(monkeypatch, enabled=True))
    avm = _dummy_avm(estimate_minor=30000000)

    def _predict_low_band(**kwargs):
        return type(
            "Pred",
            (),
            {
                "model_version": "avm-0.2",
                "estimate_minor": 30000000,
                "low_minor": 28000000,
                "high_minor": 32000000,
                "error_band_bps": 1000,
            },
        )()

    monkeypatch.setattr(avm, "predict", _predict_low_band, raising=False)
    monkeypatch.setattr(app.state, "avm", avm, raising=False)
    client = TestClient(app)

    p = _payload()
    p["financialSpecs"]["loanAmountMinorUnits"] = 18000000
    r = client.post(URL, json=p)
    assert r.status_code == 200
    assessment = r.json()["aiAssessment"]
    assert assessment["valuation"]["valuationSource"] == "AVM"
    assert assessment["valuation"]["overvaluedFlag"] is True
    assert assessment["recommendation"] in {"APPROVE", "REFER"}



def test_disabled_skips_loading_and_serves_mock(monkeypatch):
    app = create_app(_make_settings(monkeypatch, enabled=False))
    client = TestClient(app)

    r = client.post(URL, json=_payload())
    assert r.status_code == 200
    assessment = r.json()["aiAssessment"]
    assert assessment["valuation"]["valuationSource"] == "MOCK"
    assert assessment["isMock"] is True


def test_optional_falls_back_to_mock(monkeypatch, tmp_path: Path):
    missing_model = tmp_path / "missing-model"
    app = create_app(
        _make_settings(monkeypatch, enabled=True, required=False, model_dir=missing_model)
    )
    client = TestClient(app)

    r = client.post(URL, json=_payload())
    assert r.status_code == 200
    assessment = r.json()["aiAssessment"]
    assert assessment["valuation"]["valuationSource"] == "MOCK"


def test_legacy_alias_still_serves(monkeypatch):
    app = create_app(_make_settings(monkeypatch, enabled=False))
    client = TestClient(app)

    r = client.post(LEGACY_URL, json=_payload())
    assert r.status_code == 200
    assessment = r.json()["aiAssessment"]
    assert assessment["valuation"]["valuationSource"] == "MOCK"
