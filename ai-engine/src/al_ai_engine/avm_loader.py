"""Version-checked access to the single cached AVM instance."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .avm import AvmError, AvmModel, get_avm

log = logging.getLogger("ai_engine.avm_loader")


def _check_metadata(version_dir: Path, version: str) -> None:
    meta_path = version_dir / "metadata.json"
    if not meta_path.is_file():
        raise AvmError(f"metadata.json missing in {version_dir}")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AvmError(f"metadata.json in {version_dir} is not valid JSON") from exc
    declared = meta.get("modelVersion")
    if declared != version:
        raise AvmError(
            f"metadata modelVersion {declared!r} does not match requested {version!r}"
        )


def load_avm(model_dir: str, version: str) -> AvmModel:
    version_dir = Path(model_dir) / version
    _check_metadata(version_dir, version)
    model = get_avm(str(version_dir))
    log.info(
        "AVM %s ready from %s (error band %d bps)",
        model.version,
        version_dir,
        model.error_band_bps,
    )
    return model