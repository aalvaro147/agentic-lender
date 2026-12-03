"""AL-AI-E2 tests: cleaning config filters and the valuation training pipeline.

Synthetic data only. Needs the training extras: py -m pip install -e ".[dev,training]"
The cleaning script lives in scripts/ (not a package), so it is loaded by path.
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
pytest.importorskip("joblib")
import joblib  # noqa: E402

from al_ai_engine.training import train  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "al_ai_profile_housing.py"
CONFIG = ROOT / "configs" / "al_ai_cleaning.json"


# ---------------------------------------------------------------- helpers
@pytest.fixture(scope="module")
def clean_mod():
    spec = importlib.util.spec_from_file_location("al_ai_profile_housing", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def raw_listings() -> pd.DataFrame:
    """Eight listings, each built to trigger one cleaning rule (original Daft headers)."""
    rows = [
        # title, price, beds, baths, type, area, ber, county
        ("L1 good",          400_000, 3, 2, "Detached",  120,    "B2",     "Dublin"),
        ("L2 area missing",  300_000, 3, 1, "Semi-D",    np.nan, "C1",     "Cork"),
        ("L3 site",          100_000, np.nan, np.nan, "Site", np.nan, np.nan, "Galway"),
        ("L4 northern",      200_000, 3, 1, "Detached",  90,     "D1",     "Antrim"),
        ("L5 price zero",    0,       2, 1, "Terrace",   70,     "E1",     "Kerry"),
        ("L6 price text",    "abc",   2, 1, "Apartment", 60,     "G",      "Mayo"),
        ("L7 ber exempt",    500_000, 4, 2, "Detached",  150,    "Exempt", "Wicklow"),
        ("L8 area huge",     250_000, 3, 1, "Detached",  5000,   "B3",     "Clare"),
    ]
    return pd.DataFrame(rows, columns=[
        "Title", "Price", "Number of Bedrooms", "Number of Bathrooms",
        "Property Type", "Floor Area (m2)", "BER Rating", "County",
    ])


@pytest.fixture
def run_cleaning(clean_mod, tmp_path, monkeypatch):
    def _run(cfg: dict, raw: pd.DataFrame | None = None):
        raw_path, cfg_path = tmp_path / "raw.csv", tmp_path / "cfg.json"
        out_path = tmp_path / "out" / "clean.csv"
        (raw_listings() if raw is None else raw).to_csv(raw_path, index=False)
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        monkeypatch.setattr(sys, "argv", [
            "clean", "--config", str(cfg_path),
            "--raw", str(raw_path), "--out", str(out_path),
        ])
        clean_mod.main()
        return pd.read_csv(out_path), out_path
    return _run


def training_frame(n: int = 240) -> pd.DataFrame:
    """Synthetic listings with a clear price signal and some missing floor areas."""
    rng = np.random.default_rng(0)
    county = rng.choice(["Dublin", "Cork", "Galway", "Mayo"], n)
    mult = pd.Series(county).map({"Dublin": 1.6, "Cork": 1.1, "Galway": 1.0, "Mayo": 0.7}).to_numpy()
    area = rng.uniform(40, 250, n)
    beds = rng.integers(1, 6, n)
    price = (area * 2500 + beds * 20_000) * mult * rng.lognormal(0, 0.05, n)
    df = pd.DataFrame({
        "price_eur": price.round(0),
        "floor_area_sqm": area.round(1),
        "bedrooms": beds,
        "county": county,
        "property_type": rng.choice(["Detached", "Semi-D", "Apartment"], n),
        "ber_rating": rng.choice(["A3", "B2", "C1", "D1", "UNKNOWN"], n),
    })
    df.loc[rng.choice(n, 30, replace=False), "floor_area_sqm"] = np.nan
    return df


def run_train(tmp_path, monkeypatch, csv: Path, version="avm-test", force=False):
    args = ["train", "--data", str(csv), "--version", version,
            "--out-dir", str(tmp_path / "models")]
    if force:
        args.append("--force")
    monkeypatch.setattr(sys, "argv", args)
    train.main()
    return tmp_path / "models" / version


# ------------------------------------------------- cleaning config: defaults
def test_all_switches_default_to_false(clean_mod):
    switches = {k: v for k, v in clean_mod.DEFAULTS.items() if isinstance(v, bool)}
    assert switches, "no boolean switches found"
    assert not any(switches.values())


def test_missing_config_file_uses_defaults(clean_mod, tmp_path):
    assert clean_mod.load_config(tmp_path / "nope.json") == clean_mod.DEFAULTS


def test_unknown_config_key_is_rejected(clean_mod, tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"remove_sitez": True}))
    with pytest.raises(SystemExit):
        clean_mod.load_config(p)


def test_underscore_keys_are_ignored(clean_mod, tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"_comment": "note", "remove_sites": True}))
    cfg = clean_mod.load_config(p)
    assert cfg["remove_sites"] is True and "_comment" not in cfg


def test_invalid_fill_method_is_rejected(clean_mod, tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"area_fill_method": "mode"}))
    with pytest.raises(SystemExit):
        clean_mod.load_config(p)


@pytest.mark.skipif(not CONFIG.exists(), reason="configs/al_ai_cleaning.json not present")
def test_committed_config_is_valid_and_all_off(clean_mod):
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    keys = {k for k in cfg if not k.startswith("_")}
    assert keys <= set(clean_mod.DEFAULTS)
    assert not any(v for v in cfg.values() if isinstance(v, bool))


# ---------------------------------------------------- cleaning config: filters
def test_all_off_keeps_every_row_and_fills_area(run_cleaning):
    df, _ = run_cleaning({})
    assert len(df) == 8
    assert df["floor_area_sqm"].notna().all()  # default fill = mean


def test_blank_rows_are_always_dropped(run_cleaning):
    raw = pd.concat([raw_listings(), pd.DataFrame([{}])], ignore_index=True)
    df, _ = run_cleaning({}, raw)
    assert len(df) == 8


def test_remove_duplicates(run_cleaning):
    raw = pd.concat([raw_listings(), raw_listings().iloc[[0]]], ignore_index=True)
    assert len(run_cleaning({}, raw)[0]) == 9
    assert len(run_cleaning({"remove_duplicates": True}, raw)[0]) == 8


def test_remove_sites(run_cleaning):
    df, _ = run_cleaning({"remove_sites": True})
    assert len(df) == 7 and "Site" not in set(df["property_type"])


def test_exclude_property_types_is_case_insensitive(run_cleaning):
    df, _ = run_cleaning({"exclude_property_types": ["apartment", "SITE"]})
    assert len(df) == 6


def test_remove_outside_country(run_cleaning):
    df, _ = run_cleaning({"remove_outside_country": True})
    assert len(df) == 7 and "Antrim" not in set(df["county"])


def test_remove_ber_unknown(run_cleaning):
    df, _ = run_cleaning({"remove_ber_unknown": True})
    assert len(df) == 6 and "UNKNOWN" not in set(df["ber_rating"])


def test_unrecognised_ber_is_labelled_unknown_when_kept(run_cleaning):
    df, _ = run_cleaning({})
    assert (df["ber_rating"] == "UNKNOWN").sum() == 2  # blank and "Exempt"


def test_remove_invalid_price_covers_zero_and_text(run_cleaning):
    df, _ = run_cleaning({"remove_invalid_price": True})
    assert len(df) == 6 and df["price_eur"].between(20_000, 10_000_000).all()


def test_invalid_price_is_kept_when_switch_off(run_cleaning):
    df, _ = run_cleaning({})
    assert (df["price_eur"] == 0).any() and df["price_eur"].isna().any()


def test_remove_rows_missing_area(run_cleaning):
    df, _ = run_cleaning({"remove_rows_missing_area": True})
    assert len(df) == 6 and df["floor_area_sqm"].notna().all()


def test_area_fill_none_leaves_missing(run_cleaning):
    df, _ = run_cleaning({"area_fill_method": "none"})
    assert df["floor_area_sqm"].isna().sum() == 2


def test_area_out_of_range_then_fill_mean(run_cleaning):
    cfg = {"area_out_of_range_as_missing": True, "area_fill_method": "mean"}
    df, _ = run_cleaning(cfg)
    assert len(df) == 8
    # valid areas: 120, 90, 70, 60, 150 -> mean 98
    assert df["floor_area_sqm"].isna().sum() == 0
    assert (df["floor_area_sqm"] == 98).sum() == 3  # L2, L3, L8


def test_area_out_of_range_then_remove_missing(run_cleaning):
    cfg = {"area_out_of_range_as_missing": True, "remove_rows_missing_area": True}
    df, _ = run_cleaning(cfg)
    assert len(df) == 5


def test_price_per_sqm_outliers(run_cleaning):
    df, _ = run_cleaning({"remove_price_per_sqm_outliers": True,
                          "area_fill_method": "none"})
    assert len(df) == 6  # removes price 0 (EUR 0/m2) and EUR 50/m2; text price kept (unknown)


def test_report_file_is_written(run_cleaning):
    df, out = run_cleaning({"remove_sites": True})
    report = json.loads(out.with_name("clean_report.json").read_text())
    assert report["rawRows"] == 8 and report["finalRows"] == len(df) == 7
    assert report["config"]["remove_sites"] is True
    assert any(s["step"] == "remove sites" and s["removed"] == 1 for s in report["steps"])


# ------------------------------------------------------------ training: pipeline
def test_candidate_models_present():
    assert set(train.candidates()) == {"baseline_median", "ridge", "hist_gradient_boosting"}


def test_features_exclude_identifying_and_unavailable_fields():
    for banned in ("title", "Title", "listing_views", "latitude", "longitude", "bathrooms"):
        assert banned not in train.FEATURES


@pytest.mark.parametrize("name", ["baseline_median", "ridge", "hist_gradient_boosting"])
def test_pipeline_handles_missing_values_and_returns_eur(name):
    df = training_frame()
    model = train.build_pipeline(train.candidates()[name]).fit(
        df[train.FEATURES], df[train.TARGET])
    pred = model.predict(df[train.FEATURES])
    assert pred.shape == (len(df),)
    assert np.isfinite(pred).all() and (pred > 0).all()
    assert pred.mean() > 10_000  # EUR scale, not log scale


def test_pipeline_handles_unseen_category_and_missing_inputs():
    df = training_frame()
    model = train.build_pipeline(train.candidates()["ridge"]).fit(
        df[train.FEATURES], df[train.TARGET])
    new = pd.DataFrame([{
        "floor_area_sqm": np.nan, "bedrooms": 3, "county": "Narnia",
        "property_type": "Castle", "ber_rating": np.nan,
    }])
    value = model.predict(new[train.FEATURES])[0]
    assert np.isfinite(value) and value > 0


def test_area_imputer_is_fitted_on_training_data_only():
    df = training_frame()
    model = train.build_pipeline(train.candidates()["ridge"])
    train_df = df.iloc[:100]
    model.fit(train_df[train.FEATURES], train_df[train.TARGET])
    imputer = model.regressor_.named_steps["pre"].named_transformers_["num"].named_steps["impute"]
    expected = train_df["floor_area_sqm"].median()
    assert imputer.statistics_[0] == pytest.approx(expected)


def test_sha256_of_is_stable_and_content_sensitive(tmp_path):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text("x"), b.write_text("y")
    assert train.sha256_of(a) == train.sha256_of(a) != train.sha256_of(b)


# ------------------------------------------------------- training: end to end
@pytest.fixture
def data_csv(tmp_path):
    p = tmp_path / "clean.csv"
    training_frame().to_csv(p, index=False)
    return p


def test_training_saves_model_and_metadata(tmp_path, monkeypatch, data_csv):
    out = run_train(tmp_path, monkeypatch, data_csv)
    assert (out / "model.joblib").exists() and (out / "metadata.json").exists()

    meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert meta["modelVersion"] == "avm-test"
    assert meta["selectedModel"] in train.candidates()
    assert meta["targetTransform"] == "log1p"
    assert meta["features"] == {"numeric": train.NUMERIC, "categorical": train.CATEGORICAL}
    assert meta["dataset"]["sha256"] == train.sha256_of(data_csv)
    assert meta["dataset"]["trainRows"] + meta["dataset"]["testRows"] == meta["dataset"]["rows"]
    assert "asking price" in meta["dataset"]["targetMeaning"]
    for key in ("mae_eur", "rmse_eur", "median_abs_pct_error", "r2"):
        assert key in meta["testMetrics"] and key in meta["baselineTestMetrics"]
    assert set(meta["cvMaeEur"]) == set(train.candidates())
    assert meta["seed"] == train.SEED


def test_selected_model_beats_baseline_on_clear_signal(tmp_path, monkeypatch, data_csv):
    out = run_train(tmp_path, monkeypatch, data_csv)
    meta = json.loads((out / "metadata.json").read_text(encoding="utf-8"))
    assert meta["testMetrics"]["mae_eur"] < meta["baselineTestMetrics"]["mae_eur"]


def test_saved_model_reloads_and_predicts(tmp_path, monkeypatch, data_csv):
    out = run_train(tmp_path, monkeypatch, data_csv)
    model = joblib.load(out / "model.joblib")
    row = pd.DataFrame([{"floor_area_sqm": 100.0, "bedrooms": 3, "county": "Dublin",
                         "property_type": "Detached", "ber_rating": "B2"}])
    assert model.predict(row[train.FEATURES])[0] > 0


def test_training_is_reproducible(tmp_path, monkeypatch, data_csv):
    first = run_train(tmp_path, monkeypatch, data_csv, version="avm-a")
    second = run_train(tmp_path, monkeypatch, data_csv, version="avm-b")
    m1 = json.loads((first / "metadata.json").read_text())
    m2 = json.loads((second / "metadata.json").read_text())
    assert m1["testMetrics"] == m2["testMetrics"]
    assert m1["selectedModel"] == m2["selectedModel"]


def test_existing_version_is_not_overwritten_without_force(tmp_path, monkeypatch, data_csv):
    run_train(tmp_path, monkeypatch, data_csv)
    with pytest.raises(SystemExit):
        run_train(tmp_path, monkeypatch, data_csv)
    run_train(tmp_path, monkeypatch, data_csv, force=True)  # allowed


def test_missing_column_stops_training(tmp_path, monkeypatch):
    bad = tmp_path / "bad.csv"
    training_frame().drop(columns=["county"]).to_csv(bad, index=False)
    with pytest.raises(SystemExit):
        run_train(tmp_path, monkeypatch, bad)


def test_rows_without_price_are_dropped_before_training(tmp_path, monkeypatch):
    df = training_frame()
    df.loc[:9, "price_eur"] = np.nan
    csv = tmp_path / "with_nan.csv"
    df.to_csv(csv, index=False)
    out = run_train(tmp_path, monkeypatch, csv)
    meta = json.loads((out / "metadata.json").read_text())
    assert meta["dataset"]["rows"] == len(df) - 10