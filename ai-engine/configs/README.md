# AL-AI Cleaning Configuration

Controls `scripts/al_ai_profile_housing.py` through `configs/al_ai_cleaning.json`.

- Every switch defaults to `false`. With all switches off, only fully blank rows are removed.
- The JSON file needs only the keys you want to change. Missing keys use the defaults below.
- Keys starting with `_` are ignored, so they can be used as comments.
- An unknown key stops the script with an error, which catches typos.
- Default paths are resolved from `ai-engine/`, so the script can be run from any folder.

Files:

- `al_ai_cleaning.json`: all switches off (default run).
- `al_ai_cleaning_strict.json`: AL-AI-E2 strict profile (all filters on, `price_min_eur` 10000).

Run:

```powershell
py scripts/al_ai_profile_housing.py
py scripts/al_ai_profile_housing.py --config configs/al_ai_cleaning_strict.json
```

Outputs: `data/processed/daft_clean.csv` and `data/processed/daft_clean_report.json`. The report lists each step, how many rows it removed, and the config used.

## Options

| Option | Default | `true` | `false` |
|---|---|---|---|
| `remove_duplicates` | `false` | Remove exact duplicate rows | Keep |
| `remove_rows_missing_area` | `false` | Remove rows with missing floor area | Fill using `area_fill_method` |
| `area_fill_method` | `"mean"` | n/a | `mean`, `median`, or `none` (leave missing) |
| `area_out_of_range_as_missing` | `false` | Area outside `area_min_sqm` to `area_max_sqm` becomes missing, then is removed or filled per the options above | Keep out-of-range areas |
| `area_min_sqm` / `area_max_sqm` | `10` / `1000` | Range used by the option above | n/a |
| `remove_invalid_price` | `false` | Remove rows where price is non-numeric, 0, negative, or outside `price_min_eur` to `price_max_eur` | Keep all prices |
| `price_min_eur` / `price_max_eur` | `20000` / `10000000` | Range used by the option above | n/a |
| `remove_sites` | `false` | Remove `Site` listings | Keep |
| `exclude_property_types` | `[]` | Remove the listed types, e.g. `["Property", "Studio"]` | Empty list removes none |
| `remove_outside_country` | `false` | Keep only counties in `allowed_counties` (also removes rows with no county) | Keep all |
| `allowed_counties` | 26 Republic of Ireland counties | List used by the option above | n/a |
| `remove_ber_unknown` | `false` | Remove rows where BER is missing or unrecognised | Keep, labelled `UNKNOWN` |
| `remove_missing_county` | `false` | Remove rows with no county | Keep |
| `remove_missing_property_type` | `false` | Remove rows with no property type | Keep |
| `remove_missing_bedrooms` | `false` | Remove rows with no bedroom count | Keep |
| `remove_bedrooms_out_of_range` | `false` | Remove rows outside `bedrooms_min` to `bedrooms_max` (missing values are kept) | Keep |
| `bedrooms_min` / `bedrooms_max` | `0` / `12` | Range used by the option above | n/a |
| `remove_price_per_sqm_outliers` | `false` | Remove rows with price per m² outside `price_per_sqm_min` to `price_per_sqm_max`. Only rows with a known area are tested | Keep |
| `price_per_sqm_min` / `price_per_sqm_max` | `500` / `25000` | Range used by the option above (placeholders, review after profiling) | n/a |
