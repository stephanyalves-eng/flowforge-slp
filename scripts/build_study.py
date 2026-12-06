"""Compute the study (optimization S0-S3 + simulation) and write it for the app and Power BI.

Usage: uv run python scripts/build_study.py [--out data/processed/study] [--replications N]
All data is SYNTHETIC.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from flowforge.analytics.study import compute_study, write_study

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plant-config", type=Path, default=ROOT / "configs" / "plant_ff-slp-002.yaml")
    ap.add_argument("--opt-config", type=Path, default=ROOT / "configs" / "optimization.yaml")
    ap.add_argument("--sim-config", type=Path, default=ROOT / "configs" / "simulation.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "study")
    ap.add_argument("--replications", type=int, default=None, help="override (default: config)")
    args = ap.parse_args(argv)
    study = compute_study(
        args.plant_config,
        args.opt_config,
        args.sim_config,
        args.replications,
        progress=lambda m: print(m, flush=True),
    )
    path = write_study(study, args.out)
    print(f"Wrote study ({len(study.tables)} tables) to {path.parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
