"""Cleaning script: defaults all-off, typo detection, strict filters."""
import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("clean", ROOT / "scripts/al_ai_profile_housing.py")
clean = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clean)

ROWS = [  # price, beds, baths, type, area, ber, county
    (350000, 3, 2, "House", 110, "B2", "Dublin"),
    (350000, 3, 2, "House", 110, "B2", "Dublin"),        # duplicate
    (0, 2, 1, "Apartment", 70, "C1", "Cork"),            # invalid price
    (90000, None, None, "Site", None, None, "Galway"),   # site
    (250000, 3, 1, "House", 95, "XX", "Antrim"),         # bad BER, outside ROI
    (300000, 4, 2, "Bungalow", None, "D1", "Kerry"),     # missing area
]


@pytest.fixture
def raw(tmp_path):
    cols = list(clean.COLS)
    df = pd.DataFrame(ROWS, columns=cols)
    df.loc[len(df)] = [None] * len(cols)                 # fully blank row
    path = tmp_path / "raw.csv"
    df.to_csv(path, index=False)
    return path


def run(tmp_path, raw, cfg, monkeypatch):
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg))
    out = tmp_path / "out.csv"
    monkeypatch.setattr(
        sys,
        "argv",
        ["al_ai_profile_housing.py", "--config", str(cfg_path), "--raw", str(raw), "--out", str(out)],
    )
    clean.main()
    return pd.read_csv(out)


def test_defaults_are_all_off():
    flags = {k: v for k, v in clean.DEFAULTS.items() if k.startswith("remove_") or k.endswith("_as_missing")}
    assert flags and not any(flags.values())
    assert json.loads((ROOT / "configs/al_ai_cleaning.json").read_text())["remove_duplicates"] is False


def test_all_off_only_drops_blank_rows(tmp_path, raw, monkeypatch):
    df = run(tmp_path, raw, {}, monkeypatch)
    assert len(df) == len(ROWS)
    assert df["floor_area_sqm"].notna().all()            # mean fill


def test_unknown_key_rejected(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text('{"remove_duplicate": true}')
    with pytest.raises(SystemExit):
        clean.load_config(p)


def test_strict_config(tmp_path, raw, monkeypatch):
    cfg = json.loads((ROOT / "configs/al_ai_cleaning_strict.json").read_text())
    df = run(tmp_path, raw, cfg, monkeypatch)
    assert df["county"].tolist() == ["Dublin"]
    report = json.loads((tmp_path / "out_report.json").read_text())
    assert report["finalRows"] == 1
