"""build_valuation: minor units, error band, verified LTV, advisory flag."""
import pytest

from al_ai_engine.firestore_adapter import build_valuation
from al_ai_engine.schemas import Valuation

from helpers import StubAvm, make_payload


def _valuation(raw: dict) -> Valuation:
    """Validate through the schema, ignoring keys the schema does not declare."""
    allowed = set(Valuation.model_fields)
    return Valuation(**{k: v for k, v in raw.items() if k in allowed})


def _flag_field() -> str:
    """The overvaluation flag was renamed once already; find it, don't hardcode."""
    names = [n for n in Valuation.model_fields if "overvalu" in n.lower()]
    assert len(names) == 1, f"expected exactly one overvaluation flag, found {names}"
    return names[0]


@pytest.fixture
def application():
    return make_payload()


def test_minor_units_band_and_version(application):
    avm = StubAvm(estimate_minor=51_813_140, band_bps=2029)
    v = _valuation(build_valuation(avm, application))
    assert v.estimatedValueMinorUnits == 51_813_140
    assert v.valueLowMinorUnits < v.estimatedValueMinorUnits < v.valueHighMinorUnits
    assert v.errorBandBps == 2029
    assert v.modelVersion == "avm-0.2"


def test_ltv_uses_lower_of_asking_and_estimate(application):
    # estimate above asking -> basis is asking (35,000,000)
    v = _valuation(build_valuation(StubAvm(estimate_minor=51_813_140), application))
    assert v.ltvBps == 5714

    # estimate below asking -> basis is the estimate (30,000,000)
    v = _valuation(build_valuation(StubAvm(estimate_minor=30_000_000), application))
    assert v.ltvBps == 6667


def test_flag_only_beyond_error_band(application):
    flag = _flag_field()

    # band 2029 bps on 25,000,000 -> high = 30,072,500; asking 35,000,000 exceeds it
    over = _valuation(build_valuation(StubAvm(estimate_minor=25_000_000), application))
    assert getattr(over, flag) is True

    # asking 29,000,000 sits inside the band
    inside = make_payload(asking=29_000_000)
    within = _valuation(build_valuation(StubAvm(estimate_minor=25_000_000), inside))
    assert getattr(within, flag) is False


def test_asking_vs_estimate_bps(application):
    v = _valuation(build_valuation(StubAvm(estimate_minor=50_000_000), application))
    # (35,000,000 - 50,000,000) * 10_000 / 50,000,000 = -3000
    assert v.askingVsEstimateBps == -3000