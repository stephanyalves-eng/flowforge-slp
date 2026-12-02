"""Generate the FF-SLP-001 synthetic dataset: validate, then export CSV/Parquet + manifest."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from flowforge.core.config import load_plant_config
from flowforge.data.export import export_dataset
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import validate_all

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", type=Path, default=ROOT / "configs" / "plant.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "synthetic" / "FF-SLP-001")
    args = ap.parse_args(argv)

    cfg = load_plant_config(args.config)
    ds = generate_dataset(cfg)
    report = validate_all(ds)
    for issue in report.issues:
        print(f"{issue.severity.value.upper()} [{issue.code}] {issue.message}")
    if not report.ok:
        return 1
    manifest = export_dataset(ds, args.out)
    print(
        f"Wrote synthetic dataset {ds.provenance.dataset_id} (seed {cfg.random_seed}): {manifest}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
