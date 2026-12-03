# Daft.ie Housing Dataset (`AL-AI-E2-01`)

## Source & Licence
- **Source:** Daft.ie property listings dataset (`data/raw/daft_housing_data.csv`).
- **Licence / Provenance:** Record the exact dataset licence, collection/export date, and academic/project usage terms from your raw dataset source before publishing externally.
- **Target Meaning:** `price_eur` represents the listed/asking price in EUR from Daft.ie (`Price`), **not** a formal RICS/valuation survey.

## Features & Target
- **Target:** `price_eur` (numeric EUR asking price).
- **Model Features (`train.py`):**
  - Numeric: `floor_area_sqm`, `bedrooms`
  - Categorical: `county`, `property_type`, `ber_rating`
- **Profiling Script (`al_ai_profile_housing.py`):** Also profiles `bathrooms` and raw listing counts.

## Cleaning & Outlier Handling
- Driven by JSON config (`configs/al_ai_cleaning.json` for profiling; `configs/al_ai_cleaning_strict.json` for strict cleaning) via `scripts/al_ai_profile_housing.py`.
- Handles blank rows, duplicate listings, invalid/non-positive prices, out-of-range bedrooms/floor area, price-per-m² outliers, and non-Irish counties, writing `daft_clean.csv` and `daft_clean_report.json`.