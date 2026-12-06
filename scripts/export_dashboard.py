"""Export a study as a Power BI star schema (CSV + Parquet) under dashboards/exports.

Usage: uv run python scripts/export_dashboard.py [--study data/processed/study] [--out DIR]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from flowforge.analytics.study import load_study
from flowforge.reporting.export import export_powerbi

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--study", type=Path, default=ROOT / "data" / "processed" / "study")
    ap.add_argument("--dataset", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=ROOT / "dashboards" / "exports" / "ff-slp-002")
    args = ap.parse_args(argv)
    manifest = export_powerbi(load_study(args.study, args.dataset), args.out)
    print(f"Wrote Power BI export to {manifest.parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
