"""Load and validate datasets from disk, and run the complete validation suite."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from flowforge.core.provenance import file_sha256
from flowforge.core.schemas import (
    Department,
    Flow,
    FlowForgeDataset,
    LayoutAssignment,
    PlantSpec,
    Product,
    Provenance,
    Relationship,
    Resource,
    RoutingStep,
    Slot,
)
from flowforge.core.validation import ValidationReport, assert_valid, validate_dataset
from flowforge.data.export import MANIFEST_NAME
from flowforge.data.generator import BASELINE_LAYOUT_ID
from flowforge.geometry.constraints import validate_geometry

_MODELS: dict[str, Any] = {
    "departments": Department,
    "products": Product,
    "routing": RoutingStep,
    "flows": Flow,
    "relationships": Relationship,
    "slots": Slot,
    "layouts": LayoutAssignment,
    "resources": Resource,
}


def validate_all(ds: FlowForgeDataset) -> ValidationReport:
    """Cross-table integrity + geometry checks."""
    return validate_dataset(ds).merged(validate_geometry(ds, BASELINE_LAYOUT_ID))


def verify_manifest(directory: Path) -> list[str]:
    """Return a list of problems (empty when every file matches its recorded checksum)."""
    manifest = json.loads((directory / MANIFEST_NAME).read_text(encoding="utf-8"))
    problems: list[str] = []
    for name, meta in manifest["files"].items():
        path = directory / name
        if not path.exists():
            problems.append(f"missing file {name}")
        elif file_sha256(path) != meta["sha256"]:
            problems.append(f"checksum mismatch {name}")
    return problems


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    cleaned = df.astype(object).where(df.notna(), None)
    return [{str(k): v for k, v in rec.items()} for rec in cleaned.to_dict(orient="records")]


def load_dataset(directory: Path, *, validate: bool = True) -> FlowForgeDataset:
    """Load a dataset exported by :func:`flowforge.data.export.export_dataset` (CSV files)."""
    problems = verify_manifest(directory)
    if problems:
        raise ValueError("manifest verification failed: " + "; ".join(problems))
    parts: dict[str, Any] = {}
    for name, model in _MODELS.items():
        df = pd.read_csv(directory / f"{name}.csv")
        parts[name] = tuple(model.model_validate(rec) for rec in _records(df))
    plant = PlantSpec.model_validate_json((directory / "plant.json").read_text(encoding="utf-8"))
    prov = Provenance.model_validate_json(
        (directory / "provenance.json").read_text(encoding="utf-8")
    )
    ds = FlowForgeDataset(provenance=prov, plant=plant, **parts)
    if validate:
        assert_valid(validate_all(ds))
    return ds
