# AI Engine — Agentic Lender

Valuation, market context, and multi-agent underwriting assessment service for the Agentic Lender platform. Built with FastAPI, a trained AVM (`avm-v1.0.0`), a resilient market search tool, a four-agent LangGraph deliberation workflow, and a Firestore adapter aligned with the AL-Core `APPLIED` $\rightarrow$ `AI_DELIBERATED` contract.

All commands below are PowerShell, run from `ai-engine`, and use `py` as the interpreter.

---

## 1. What is working

| Area | State | Evidence |
|---|---|---|
| Test suite | Passing (119 tests) | `py -m pytest -v` |
| AVM artefact `models/avm-v1.0.0` | Loads | `avmLoaded: true`, `modelVersion: "avm-v1.0.0"`, `errorBandBps: 1730` |
| `GET /health` | Working | Returns model state, error band, and active valuation source |
| `POST /v1/assess-application` | Working | Returns AVM valuation, Python affordability math, market context, and committee memo |
| Market search tool (`E4-01`) | Working | `market_search.py` retrieves central bank/mortgage trends with sources and timeout/fallback warnings |
| LangGraph committee (`E5-01`–`E5-03`) | Working | `committee_graph.py` runs 4-agent deliberation (`APPROVE` / `CONDITIONALLY_APPROVE` / `DECLINE`) + human-review memo |
| Cleaning pipeline (`E2-01`) | Working | `scripts/al_ai_profile_housing.py` + `configs/al_ai_cleaning_strict.json` (7,624 cleaned rows) |
| Training CLI (`E2-02`–`E2-03`) | Working | `py -m al_ai_engine.training.train` with train-only preprocessing & `log1p` target transform |
| Firestore adapter & sync | Working | Polls `status == "APPLIED"`, normalizes Core schema aliases, writes `aiAssessment`, advances to `AI_DELIBERATED` |
| `web/` & `al-core-ledger/` | Separate | Sibling modules owned by teammates; untouched by AI Engine |

### Model card — `avm-v1.0.0`

| Field | Value |
|---|---|
| Algorithm | `hist_gradient_boosting` (selected via 5-fold CV against `baseline_median` and `ridge`) |
| Target transform | `log1p` (`expm1` inverse) |
| Numeric features | `floor_area_sqm`, `bedrooms` |
| Categorical features | `county`, `property_type`, `ber_rating` |
| Dataset | `data/processed/daft_clean.csv` (7,624 rows after strict cleaning) |
| Error band | `1730` bps (17.30% median absolute percentage error on held-out test set) |
| Seed | `42` |

The target is the Daft.ie asking price in EUR. It is not a professional valuation and the API labels it as such.

---

## 2. Repository layout

```text
ai-engine/
├── configs/
│   ├── al_ai_cleaning.json          # default config (all filters off for profiling)
│   ├── al_ai_cleaning_strict.json   # strict cleaning rules used for avm-v1.0.0
│   └── al_ai_cleaning_README.md
├── data/
│   ├── raw/                         # raw extracts (git-ignored)
│   └── processed/                   # daft_clean.csv + daft_clean_report.json
├── docs/
│   ├── api_contract.md
│   ├── committee_graph.md
│   ├── dataset-daft.md
│   └── market_search.md
├── fixtures/
│   ├── requests/
│   └── responses/
├── models/
│   └── avm-v1.0.0/
│       ├── metadata.json
│       └── model.joblib
├── scripts/
│   └── al_ai_profile_housing.py
├── src/
│   └── al_ai_engine/
│       ├── __init__.py
│       ├── avm.py                   # AvmModel, predict, error band
│       ├── avm_loader.py            # version-checked cached loader
│       ├── committee_graph.py       # LangGraph 4-agent deliberation + credit memo
│       ├── config.py                # settings and env parsing
│       ├── firestore_adapter.py     # APPLIED -> AI_DELIBERATED transactional store
│       ├── main.py                  # FastAPI app entrypoint
│       ├── market_search.py         # central bank & mortgage benchmark search + fallback
│       ├── mock_service.py          # deterministic financial math & fallback rules
│       ├── routes.py                # HTTP endpoints (/health, /v1/assess-application)
│       ├── schemas.py               # Pydantic input/output contracts + Core alias normalization
│       ├── service.py               # FastAPI lifespan & AVM startup wiring
│       └── training/
│           ├── __init__.py
│           └── train.py             # train-only preprocessing, CV selection & artifact export
├── tests/
├── .env.example
├── .gitignore
├── check_avm.py
├── pyproject.toml
└── README.md



# AL AI Engine — Team Setup & Quickstart Guide

This guide explains how to set up, run, and test the **AL AI Engine** on a local machine. All commands assume you are inside the `ai-engine` directory of the repository.

---

## 1. Prerequisites

- **Python 3.11 or newer**
- **Git**

Verify your Python installation:
- **Windows (PowerShell):** `py --version`
- **macOS / Linux:** `python3 --version`

---

## 2. Virtual Environment & Dependencies

### Windows (PowerShell)
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install --upgrade pip
py -m pip install -e ".[dev,training]"
py -m pip install langgraph
```

*(If PowerShell blocks script activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` first.)*

### macOS / Linux (Bash / Zsh)
```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -e ".[dev,training]"
python3 -m pip install langgraph
```

---

## 3. Environment Configuration

Copy the example environment file and configure as needed:

- **Windows (PowerShell):** `Copy-Item .env.example .env`
- **macOS / Linux:** `cp .env.example .env`

| Variable | Default | Description |
|---|---|---|
| `AVM_ENABLED` | `true` | Uses the trained valuation model when `true`; uses mock estimates when `false` |
| `AVM_REQUIRED` | `false` | Fails startup if `true` and the model artifact cannot be loaded |
| `AVM_MODEL_DIR` | `models` | Parent directory containing versioned model folders |
| `AVM_VERSION` | `avm-v1.0.0` | Model version directory to load |
| `MARKET_SEARCH_ENDPOINT_URL` | `""` | Optional live search JSON endpoint; uses reference sources and fallback if empty |
| `MARKET_SEARCH_TIMEOUT_SECONDS` | `3.0` | Timeout in seconds before market search degrades safely with a warning |
| `FIREBASE_SERVICE_ACCOUNT_PATH` | — | Path to Firebase Admin service account JSON (only needed for live Firestore sync) |

---

## 4. Prepare Data & Train the AVM (Optional if Model Artifact Already Exists)

If `models/avm-v1.0.0` is not already present locally, clean the raw housing CSV and train the model:

### Windows (PowerShell)
```powershell
py scripts/al_ai_profile_housing.py --config configs/al_ai_cleaning_strict.json --raw data/raw/daft_housing_data.csv --out data/processed/daft_clean.csv
$env:PYTHONPATH="src"
py -m al_ai_engine.training.train --data data/processed/daft_clean.csv --version avm-v1.0.0 --out-dir models --force
```

### macOS / Linux
```bash
python3 scripts/al_ai_profile_housing.py --config configs/al_ai_cleaning_strict.json --raw data/raw/daft_housing_data.csv --out data/processed/daft_clean.csv
PYTHONPATH=src python3 -m al_ai_engine.training.train --data data/processed/daft_clean.csv --version avm-v1.0.0 --out-dir models --force
```

---

## 5. Start the API Server

### Windows (PowerShell)
```powershell
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH="src"
$env:AVM_MODEL_DIR="models"
$env:AVM_VERSION="avm-v1.0.0"
$env:AVM_ENABLED="true"
py -m uvicorn al_ai_engine.main:app --reload --port 8001
```

### macOS / Linux
```bash
source .venv/bin/activate
PYTHONPATH=src AVM_MODEL_DIR=models AVM_VERSION=avm-v1.0.0 AVM_ENABLED=true python3 -m uvicorn al_ai_engine.main:app --reload --port 8001
```

Interactive API documentation is available at `http://127.0.0.1:8001/docs`.

---

## 6. Test the Endpoints

Open a **second terminal** with `.venv` activated.

### Health Check
- **Windows (PowerShell):**
  ```powershell
  Invoke-RestMethod -Uri "http://127.0.0.1:8001/health" | ConvertTo-Json -Depth 4
  ```
- **macOS / Linux:**
  ```bash
  curl -s http://127.0.0.1:8001/health
  ```

### Sample Application Assessment (`POST /v1/assess-application`)
- **Windows (PowerShell):**
  ```powershell
  $body = @{
    applicationId = "APP-TEST-001"
    financialSpecs = @{
      loanAmountMinorUnits = 28000000
      requestedTermMonths = 300
      netMonthlyIncomeMinorUnits = 650000
      monthlyExpensesMinorUnits = 180000
      existingMonthlyDebtMinorUnits = 20000
    }
    propertySpecs = @{
      askingPriceMinorUnits = 35000000
      berRating = "B2"
      county = "Dublin"
      propertyType = "Terraced"
      floorAreaSqM = 105.0
      bedrooms = 3
    }
  } | ConvertTo-Json

  Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8001/v1/assess-application" -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 6
  ```
- **macOS / Linux:**
  ```bash
  curl -s -X POST http://127.0.0.1:8001/v1/assess-application \
    -H "Content-Type: application/json" \
    -d '{
      "applicationId": "APP-TEST-001",
      "financialSpecs": {
        "loanAmountMinorUnits": 28000000,
        "requestedTermMonths": 300,
        "netMonthlyIncomeMinorUnits": 650000,
        "monthlyExpensesMinorUnits": 180000,
        "existingMonthlyDebtMinorUnits": 20000
      },
      "propertySpecs": {
        "askingPriceMinorUnits": 35000000,
        "berRating": "B2",
        "county": "Dublin",
        "propertyType": "Terraced",
        "floorAreaSqM": 105.0,
        "bedrooms": 3
      }
    }'
  ```

---

## 7. Run Automated Tests

- **Windows (PowerShell):**
  ```powershell
  $env:PYTHONPATH="src"
  py -m pytest -v
  ```
- **macOS / Linux:**
  ```bash
  PYTHONPATH=src python3 -m pytest -v
  ```