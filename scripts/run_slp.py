"""Run the SLP analysis on a dataset and write CSV matrices plus a Markdown diagnostic report."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from flowforge.core.config import load_plant_config, load_slp_config
from flowforge.data.generator import BASELINE_LAYOUT_ID, generate_dataset
from flowforge.slp.diagnostics import diagnose_layout
from flowforge.slp.from_to import build_from_to, dominant_flows, product_quantity_analysis
from flowforge.slp.relationships import compare_relationships, derive_flow_relationships
from flowforge.slp.space_requirements import analyze_space

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plant-config", type=Path, default=ROOT / "configs" / "plant.yaml")
    ap.add_argument("--slp-config", type=Path, default=ROOT / "configs" / "slp.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "slp")
    args = ap.parse_args(argv)

    ds = generate_dataset(load_plant_config(args.plant_config))
    cfg = load_slp_config(args.slp_config)
    ft = build_from_to(ds)
    derived = derive_flow_relationships(ft, cfg.flow_thresholds)
    discrepancies = compare_relationships(
        ds.relationships, derived, ft, cfg.discrepancy_min_level_gap
    )
    space = analyze_space(ds, BASELINE_LAYOUT_ID)
    report = diagnose_layout(
        ds, BASELINE_LAYOUT_ID, ft, ds.relationships, derived, cfg, discrepancies, space
    )

    args.out.mkdir(parents=True, exist_ok=True)
    for kind in ("units_per_day", "trips_per_day", "handling_cost_per_m_day"):
        ft.to_frame(kind).to_csv(args.out / f"from_to_{kind}.csv", lineterminator="\n")
    product_quantity_analysis(ds, cfg.abc_cumulative_shares).to_csv(
        args.out / "product_quantity.csv", index=False, lineterminator="\n"
    )
    top = dominant_flows(ft, cfg.dominant_flow_cumulative_share)
    header = (
        f"> SYNTHETIC dataset {ds.provenance.dataset_id} (seed {ds.provenance.random_seed}). "
        "Not a measurement of a real plant.\n\n"
    )
    dominant = "\n".join(
        f"- {f.from_id} -> {f.to_id}: {f.units_per_day:.0f} units/day ({f.share:.1%})" for f in top
    )
    (args.out / "diagnostics.md").write_text(
        header + report.to_markdown() + "\n## Dominant flows\n\n" + dominant + "\n",
        encoding="utf-8",
    )
    print(f"Wrote SLP outputs to {args.out}; {len(report.findings)} findings.")
    return 1 if report.has_errors else 0


if __name__ == "__main__":
    sys.exit(main())
