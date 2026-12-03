"""AL-AI-E2: clean and profile the Daft housing data, driven by a JSON config.

Usage (from ai-engine/):
    py scripts/al_ai_profile_housing.py
    py scripts/al_ai_profile_housing.py --config configs/al_ai_cleaning.json
"""
import argparse
import json
from pathlib import Path

import pandas as pd

COLS = {
    "Price": "price_eur",
    "Number of Bedrooms": "bedrooms",
    "Number of Bathrooms": "bathrooms",
    "Property Type": "property_type",
    "Floor Area (m2)": "floor_area_sqm",
    "BER Rating": "ber_rating",
    "County": "county",
}
BER_VALID = {"A1", "A2", "A3", "B1", "B2", "B3", "C1", "C2", "C3",
             "D1", "D2", "E1", "E2", "F", "G"}

# Every switch is off by default. The JSON file only needs the keys you change.
DEFAULTS = {
    "remove_duplicates": False,
    "remove_rows_missing_area": False,
    "area_fill_method": "mean",          # mean | median | none
    "area_out_of_range_as_missing": False,
    "area_min_sqm": 10,
    "area_max_sqm": 1000,
    "remove_invalid_price": False,
    "price_min_eur": 20_000,
    "price_max_eur": 10_000_000,
    "remove_sites": False,
    "exclude_property_types": [],
    "remove_outside_country": False,
    "allowed_counties": [
        "Carlow", "Cavan", "Clare", "Cork", "Donegal", "Dublin", "Galway",
        "Kerry", "Kildare", "Kilkenny", "Laois", "Leitrim", "Limerick",
        "Longford", "Louth", "Mayo", "Meath", "Monaghan", "Offaly",
        "Roscommon", "Sligo", "Tipperary", "Waterford", "Westmeath",
        "Wexford", "Wicklow",
    ],
    "remove_ber_unknown": False,
    "remove_missing_county": False,
    "remove_missing_property_type": False,
    "remove_missing_bedrooms": False,
    "remove_bedrooms_out_of_range": False,
    "bedrooms_min": 0,
    "bedrooms_max": 12,
    "remove_price_per_sqm_outliers": False,
    "price_per_sqm_min": 500,            # placeholder, review after profiling
    "price_per_sqm_max": 25_000,         # placeholder, review after profiling
}


def load_config(path: Path) -> dict:
    cfg = dict(DEFAULTS)
    if path.exists():
        user = json.loads(path.read_text(encoding="utf-8"))
        user = {k: v for k, v in user.items() if not k.startswith("_")}
        unknown = sorted(set(user) - set(DEFAULTS))
        if unknown:
            raise SystemExit(f"Unknown config keys (typo?): {unknown}")
        cfg.update(user)
    else:
        print(f"Config {path} not found: using defaults (all filters off)")
    if cfg["area_fill_method"] not in ("mean", "median", "none"):
        raise SystemExit("area_fill_method must be mean, median or none")
    return cfg


class Log:
    def __init__(self):
        self.steps = []

    def run(self, label, df, keep_mask=None, enabled=True):
        before = len(df)
        if enabled and keep_mask is not None:
            df = df[keep_mask]
        removed = before - len(df)
        state = "" if enabled else "  [off]"
        print(f"{label:<36} rows: {len(df):>7}  (removed {removed}){state}")
        self.steps.append({"step": label, "enabled": enabled,
                    "rowsAfter": len(df), "removed": removed})
        return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("configs/al_ai_cleaning.json"))
    ap.add_argument("--raw", type=Path, default=Path("data/raw/daft_housing_data.csv"))
    ap.add_argument("--out", type=Path, default=Path("data/processed/daft_clean.csv"))
    args = ap.parse_args()

    cfg = load_config(args.config)
    log = Log()

    # 1. Load. Fully blank rows are structural padding and always dropped.
    raw = pd.read_csv(args.raw, low_memory=False)
    print("raw rows:", len(raw))
    missing_cols = [c for c in COLS if c not in raw.columns]
    if missing_cols:
        raise SystemExit(f"Raw file {args.raw} is missing columns: {missing_cols}")
    df = log.run("drop fully blank rows", raw.dropna(how="all"))

    # 2. Duplicates (judged on the raw listing, including title)
    df = log.run("remove exact duplicates", df,
                 ~df.duplicated(), cfg["remove_duplicates"])

    # 3. Keep and rename the model columns (title, views, features, lat/long dropped)
    df = df[list(COLS)].rename(columns=COLS).copy()

    # 4. Numeric conversion: text becomes missing instead of crashing
    for col in ["price_eur", "floor_area_sqm", "bedrooms", "bathrooms"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # 5. Tidy text
    df["ber_rating"] = df["ber_rating"].astype("string").str.strip().str.upper()
    df.loc[~df["ber_rating"].isin(BER_VALID), "ber_rating"] = "UNKNOWN"
    df["county"] = df["county"].astype("string").str.strip().str.title()
    df["property_type"] = df["property_type"].astype("string").str.strip().str.title()

    # 6. Price: non-numeric, zero, negative or outside range
    df = log.run("invalid price", df,
                 df["price_eur"].between(cfg["price_min_eur"], cfg["price_max_eur"]),
                 cfg["remove_invalid_price"])

    # 7. Property type (fillna keeps the masks plain booleans, never NA)
    ptype = df["property_type"].str.lower().fillna("")
    df = log.run("remove sites", df, ptype != "site", cfg["remove_sites"])
    excluded = [t.strip().lower() for t in cfg["exclude_property_types"]]
    ptype = df["property_type"].str.lower().fillna("")
    df = log.run("exclude property types", df, ~ptype.isin(excluded), bool(excluded))

    # 8. Country (Republic of Ireland counties)
    allowed = [c.strip().title() for c in cfg["allowed_counties"]]
    df = log.run("outside country", df, df["county"].isin(allowed),
                 cfg["remove_outside_country"])

    # 9. BER
    df = log.run("BER unknown", df, df["ber_rating"].fillna("UNKNOWN") != "UNKNOWN",
                 cfg["remove_ber_unknown"])

    # 10. Other missing fields
    df = log.run("missing county", df, df["county"].notna(), cfg["remove_missing_county"])
    df = log.run("missing property type", df, df["property_type"].notna(),
                 cfg["remove_missing_property_type"])
    df = log.run("missing bedrooms", df, df["bedrooms"].notna(),
                 cfg["remove_missing_bedrooms"])
    df = log.run("bedrooms out of range", df,
                 df["bedrooms"].isna() | df["bedrooms"].between(cfg["bedrooms_min"], cfg["bedrooms_max"]),
                 cfg["remove_bedrooms_out_of_range"])

    # 11. Floor area
    if cfg["area_out_of_range_as_missing"]:
        bad = df["floor_area_sqm"].notna() & ~df["floor_area_sqm"].between(
            cfg["area_min_sqm"], cfg["area_max_sqm"])
        print(f"{'area out of range -> missing':<36} values: {int(bad.sum())}")
        log.steps.append({"step": "area out of range -> missing", "enabled": True,
                    "valuesSetMissing": int(bad.sum())})
        df.loc[bad, "floor_area_sqm"] = pd.NA
        df["floor_area_sqm"] = pd.to_numeric(df["floor_area_sqm"])

    # Price per m2 uses only rows with a known area
    ppsqm = df["price_eur"] / df["floor_area_sqm"]
    df = log.run("price per m2 outliers", df,
                 ppsqm.isna() | ppsqm.between(cfg["price_per_sqm_min"], cfg["price_per_sqm_max"]),
                 cfg["remove_price_per_sqm_outliers"])

    if cfg["remove_rows_missing_area"]:
        df = log.run("remove rows missing area", df, df["floor_area_sqm"].notna())
    else:
        n_missing = int(df["floor_area_sqm"].isna().sum())
        method = cfg["area_fill_method"]
        if method != "none" and n_missing:
            fill = getattr(df["floor_area_sqm"], method)()
            df["floor_area_sqm"] = df["floor_area_sqm"].fillna(fill)
            print(f"{'fill missing area (' + method + ')':<36} values: {n_missing} -> {fill:.1f} m2")
            log.steps.append({"step": f"fill missing area ({method})",
                    "valuesFilled": n_missing, "fillValue": float(fill)})
        else:
            print(f"{'fill missing area':<36} none filled (method={method}, missing={n_missing})")

    # 12. Report
    print("\nMissing values (%):")
    print((df.isna().mean() * 100).round(1).to_string())
    print("\nPrice summary (EUR):")
    print(df["price_eur"].describe().round(0).to_string())
    print("\nCounty counts:\n", df["county"].value_counts().to_string())
    print("\nProperty types:\n", df["property_type"].value_counts().to_string())
    print("\nBER:\n", df["ber_rating"].value_counts().to_string())

    # 13. Save data and a report of what was applied
    args.out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    report = {"rawRows": int(len(raw)), "finalRows": int(len(df)),
              "config": cfg, "steps": log.steps}
    report_path = args.out.with_name(args.out.stem + "_report.json")
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved {len(df)} rows -> {args.out}")
    print(f"Saved cleaning report -> {report_path}")


if __name__ == "__main__":
    main()