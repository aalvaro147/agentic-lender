"""Train the AVM: cleaning, train-only preprocessing, CV selection, metadata."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEED = 42
TARGET = "price_eur"
NUMERIC = ["floor_area_sqm", "bedrooms"]
CATEGORICAL = ["county", "property_type", "ber_rating"]
FEATURES = NUMERIC + CATEGORICAL
TEST_SIZE = 0.2
CV_FOLDS = 5
TARGET_MEANING = "Daft.ie asking price in EUR, not a professional valuation"


def candidates() -> dict:
    return {
        "baseline_median": DummyRegressor(strategy="median"),
        "ridge": Ridge(alpha=1.0, random_state=SEED),
        "hist_gradient_boosting": HistGradientBoostingRegressor(random_state=SEED),
    }


def build_pipeline(estimator) -> TransformedTargetRegressor:
    numeric = Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
    ])
    categorical = Pipeline([
        ("impute", SimpleImputer(strategy="constant", fill_value="UNKNOWN")),
        ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    pre = ColumnTransformer(
        [("num", numeric, NUMERIC), ("cat", categorical, CATEGORICAL)],
        remainder="drop",
    )
    model = Pipeline([("pre", pre), ("model", estimator)])
    return TransformedTargetRegressor(regressor=model, func=np.log1p, inverse_func=np.expm1)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_training_frame(df: pd.DataFrame) -> pd.DataFrame:
    cleaned = df.dropna(how="all").drop_duplicates().copy()
    cleaned[TARGET] = pd.to_numeric(cleaned[TARGET], errors="coerce")
    cleaned = cleaned.dropna(subset=[TARGET])
    cleaned = cleaned[cleaned[TARGET] > 0]

    for col in NUMERIC:
        if col in cleaned.columns:
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    for col in CATEGORICAL:
        if col in cleaned.columns:
            cleaned[col] = cleaned[col].astype("string").str.strip().fillna("UNKNOWN")
            cleaned.loc[cleaned[col] == "", col] = "UNKNOWN"

    # Remove extreme price outliers using IQR on positive prices before splitting
    q1, q3 = cleaned[TARGET].quantile(0.25), cleaned[TARGET].quantile(0.75)
    iqr = q3 - q1
    if iqr > 0:
        low_fence = max(1_000.0, float(q1 - 3.0 * iqr))
        high_fence = float(q3 + 3.0 * iqr)
        cleaned = cleaned[cleaned[TARGET].between(low_fence, high_fence)]

    return cleaned.reset_index(drop=True)


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict:
    predicted = np.asarray(predicted, dtype=float)
    actual = np.asarray(actual, dtype=float)
    pct = np.abs(predicted - actual) / actual
    return {
        "mae_eur": float(mean_absolute_error(actual, predicted)),
        "rmse_eur": float(np.sqrt(mean_squared_error(actual, predicted))),
        "median_abs_pct_error": float(np.median(pct)),
        "r2": float(r2_score(actual, predicted)),
    }


def main() -> None:
    ap = argparse.ArgumentParser(prog="train")
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--version", required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("models"))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    out = args.out_dir / args.version
    if out.exists() and not args.force:
        raise SystemExit(f"{out} already exists; pass --force to overwrite")

    df = pd.read_csv(args.data, low_memory=False)
    missing = [c for c in FEATURES + [TARGET] if c not in df.columns]
    if missing:
        raise SystemExit(f"{args.data} is missing columns: {missing}")

    df = _clean_training_frame(df)
    if len(df) < 20:
        raise SystemExit(f"only {len(df)} usable rows; need at least 20")

    train_df, test_df = train_test_split(df, test_size=TEST_SIZE, random_state=SEED)
    x_train, y_train = train_df[FEATURES], train_df[TARGET].to_numpy()
    x_test, y_test = test_df[FEATURES], test_df[TARGET].to_numpy()

    folds = KFold(n_splits=CV_FOLDS, shuffle=True, random_state=SEED)
    cv_mae: dict[str, float] = {}
    for name, estimator in candidates().items():
        scores = cross_val_score(
            build_pipeline(estimator),
            x_train,
            y_train,
            cv=folds,
            scoring="neg_mean_absolute_error",
        )
        cv_mae[name] = float(-scores.mean())

    selected = min(cv_mae, key=cv_mae.get)
    model = build_pipeline(candidates()[selected]).fit(x_train, y_train)
    test_metrics = _metrics(y_test, model.predict(x_test))

    baseline = build_pipeline(candidates()["baseline_median"]).fit(x_train, y_train)
    baseline_metrics = _metrics(y_test, baseline.predict(x_test))

    out.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out / "model.joblib")

    metadata = {
        "modelVersion": args.version,
        "selectedModel": selected,
        "targetTransform": "log1p",
        "features": {"numeric": NUMERIC, "categorical": CATEGORICAL},
        "dataset": {
            "path": str(args.data),
            "sha256": sha256_of(args.data),
            "rows": int(len(df)),
            "trainRows": int(len(train_df)),
            "testRows": int(len(test_df)),
            "targetMeaning": TARGET_MEANING,
        },
        "testMetrics": test_metrics,
        "baselineTestMetrics": baseline_metrics,
        "cvMaeEur": cv_mae,
        "seed": SEED,
        "trainedAt": datetime.now(timezone.utc).isoformat(),
    }
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"selected {selected} (cv mae EUR {cv_mae[selected]:,.0f}) -> {out}")


if __name__ == "__main__":
    main()