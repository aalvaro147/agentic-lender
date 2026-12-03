"""Loads the trained AVM once and turns propertySpecs into a valuation."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd

FIELDS = {
    "county": "county",
    "property_type": "propertyType",
    "ber_rating": "berRating",
    "floor_area_sqm": "floorAreaSqM",
    "bedrooms": "bedrooms",
}
MIN_PLAUSIBLE_EUR = 1_000


class AvmError(RuntimeError):
    pass


@dataclass(frozen=True)
class Valuation:
    estimate_minor: int
    low_minor: int
    high_minor: int
    error_band_bps: int
    model_version: str


def _pct_to_bps(pct: float) -> int:
    value = float(pct)
    return round(value * 10_000) if abs(value) <= 1 else round(value * 100)


class AvmModel:
    def __init__(self, pipeline, metadata: dict):
        self.pipeline = pipeline
        self.metadata = metadata
        self.version = metadata["modelVersion"]
        feats = metadata["features"]
        self.numeric = list(feats["numeric"])
        self.categorical = list(feats["categorical"])
        self.error_band_bps = _pct_to_bps(metadata["testMetrics"]["median_abs_pct_error"])

    @classmethod
    def load(cls, model_dir: str | Path) -> "AvmModel":
        d = Path(model_dir)
        try:
            meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
            pipeline = joblib.load(d / "model.joblib")
        except FileNotFoundError as exc:
            raise AvmError(f"AVM artefact not found in {d}") from exc
        except (OSError, ValueError) as exc:
            raise AvmError(f"AVM artefact in {d} is unreadable: {exc}") from exc
        return cls(pipeline, meta)

    def predict(self, **features) -> Valuation:
        row = {c: features.get(c) for c in self.numeric + self.categorical}
        for c in self.numeric:
            row[c] = math.nan if row[c] is None else float(row[c])
        for c in self.categorical:
            row[c] = "UNKNOWN" if row[c] is None else str(row[c])
        eur = float(self.pipeline.predict(pd.DataFrame([row]))[0])
        if not math.isfinite(eur) or eur < MIN_PLAUSIBLE_EUR:
            raise AvmError(f"Implausible prediction: {eur!r} EUR")
        est = round(eur * 100)
        band = self.error_band_bps / 10_000
        return Valuation(
            estimate_minor=est,
            low_minor=round(est * (1 - band)),
            high_minor=round(est * (1 + band)),
            error_band_bps=self.error_band_bps,
            model_version=self.version,
        )


@lru_cache(maxsize=1)
def get_avm(model_dir: str) -> AvmModel:
    return AvmModel.load(model_dir)


def features_from_property_specs(specs: dict) -> dict:
    return {col: specs.get(key) for col, key in FIELDS.items()}