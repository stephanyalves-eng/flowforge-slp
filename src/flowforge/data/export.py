"""Export a dataset to CSV + Parquet with a checksummed manifest."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from flowforge.core.provenance import canonical_json, file_sha256
from flowforge.core.schemas import FFModel, FlowForgeDataset

# Tabular tables: file stem -> dataset attribute. Plant and provenance are stored as JSON.
TABLES: dict[str, str] = {
    "departments": "departments",
    "products": "products",
    "routing": "routing",
    "flows": "flows",
    "relationships": "relationships",
    "slots": "slots",
    "layouts": "layouts",
    "resources": "resources",
}
MANIFEST_NAME = "manifest.json"


def table_frame(ds: FlowForgeDataset, name: str) -> pd.DataFrame:
    rows: tuple[FFModel, ...] = getattr(ds, TABLES[name])
    return pd.DataFrame([r.model_dump(mode="json") for r in rows])


def export_dataset(ds: FlowForgeDataset, out_dir: Path) -> Path:
    """Write all tables as CSV and Parquet plus ``plant.json``, ``provenance.json``, manifest."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for name in TABLES:
        df = table_frame(ds, name)
        csv_path = out_dir / f"{name}.csv"
        df.to_csv(csv_path, index=False, lineterminator="\n")
        pq_path = out_dir / f"{name}.parquet"
        df.to_parquet(pq_path, index=False)
        written += [csv_path, pq_path]

    for stem, model in (("plant", ds.plant), ("provenance", ds.provenance)):
        path = out_dir / f"{stem}.json"
        path.write_text(
            json.dumps(model.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        written.append(path)

    manifest: dict[str, Any] = {
        "dataset_id": ds.provenance.dataset_id,
        "schema_version": ds.provenance.schema_version,
        "random_seed": ds.provenance.random_seed,
        "is_synthetic": ds.provenance.is_synthetic,
        "files": {p.name: {"sha256": file_sha256(p), "bytes": p.stat().st_size} for p in written},
    }
    manifest_path = out_dir / MANIFEST_NAME
    manifest_path.write_text(canonical_json(manifest) + "\n", encoding="utf-8")
    return manifest_path
