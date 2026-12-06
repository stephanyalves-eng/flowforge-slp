"""Run scenarios S0-S3 (baseline, CRAFT, CP-SAT optimum, relocation frontier) on FF-SLP-002.

The objective is the handling cost per day from the dataset (flows, cost per unit-metre, routed
distances). No weights, relocation prices or horizons are used: none exist in the data. Disruption
is reported with data only (number of relocated departments and their floor area). All numbers
come from SYNTHETIC (fictitious) data.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from flowforge.core.config import load_optimization_config, load_plant_config
from flowforge.core.schemas import FlowForgeDataset
from flowforge.data.generator import BASELINE_LAYOUT_ID, generate_dataset
from flowforge.data.ingestion import validate_all
from flowforge.optimization.scenario_manager import ScenarioSet, run_scenarios

ROOT = Path(__file__).resolve().parents[1]
CLASSES = ("A", "E", "I", "O", "U", "X")


def rel_distance_by_class(ds: FlowForgeDataset, sset: ScenarioSet) -> pd.DataFrame:
    """Mean routed distance between department pairs of each qualitative REL class, per scenario.

    Diagnostic only (no numeric REL weights are used anywhere). Classes without pairs are omitted.
    """
    m = sset.model
    pos = {d: i for i, d in enumerate(m.department_ids)}
    rows = []
    for r in sset.results:
        for c in CLASSES:
            ds_ = [
                float(
                    m.distance_m[
                        r.assignment[pos[x.department_a]], r.assignment[pos[x.department_b]]
                    ]
                )
                for x in ds.relationships
                if x.closeness.value == c
            ]
            if ds_:
                rows.append(
                    {
                        "scenario_id": r.scenario_id,
                        "closeness": c,
                        "pairs": len(ds_),
                        "mean_distance_m": sum(ds_) / len(ds_),
                    }
                )
    return pd.DataFrame(rows)


def _summary(sset: ScenarioSet) -> pd.DataFrame:
    base = sset.get("S0").breakdown.handling_cost_per_day
    rows = []
    for r in sset.results:
        b, s = r.breakdown, r.solver
        rows.append(
            {
                "scenario_id": r.scenario_id,
                "layout_id": r.layout_id,
                "method": s.method,
                "status": s.status,
                "optimality_claim": s.optimality_claim,
                "verified_by_enumeration": s.verified_by_enumeration,
                "handling_cost_per_day": b.handling_cost_per_day,
                "relative_to_baseline": b.handling_cost_per_day / base,
                "saving_per_day": base - b.handling_cost_per_day,
                "relocated_departments": len(b.relocated_departments),
                "relocated_area_m2": r.relocated_area_m2,
                "relocated": " ".join(b.relocated_departments),
                "best_bound": s.best_bound,
                "gap": s.gap,
                "runtime_s": s.runtime_s,
                "geometry_issues": len(r.geometry_issues),
            }
        )
    return pd.DataFrame(rows)


def _report(
    sset: ScenarioSet,
    summary: pd.DataFrame,
    rel: pd.DataFrame,
    dataset_id: str,
    seed: int,
    selected: str | None = None,
) -> str:
    lines = [
        f"# Optimization report: {dataset_id}",
        "",
        f"> SYNTHETIC (fictitious) data, seed {seed}. Objective: handling cost per day from the "
        "dataset; no weights, prices or horizons are used.",
        "",
        f"Distance method: `{sset.distance_method}`. Baseline handling cost "
        f"{sset.get('S0').breakdown.handling_cost_per_day:,.2f} per day.",
        "",
        "## Scenarios and relocation/cost frontier",
        "",
        "| Scenario | Method | Status | Claim | Handling/day | vs baseline | Relocated (n) | "
        "Area moved m2 | Relocated | Verified |",
        "|---|---|---|---|---:|---:|---:|---:|---|---|",
    ]
    for row in summary.to_dict("records"):
        lines.append(
            f"| {row['scenario_id']}{' (selected)' if row['scenario_id'] == selected else ''} "
            f"| {row['method']} | {row['status']} | "
            f"{row['optimality_claim']} | {row['handling_cost_per_day']:,.2f} | "
            f"{row['relative_to_baseline']:.3f} | {row['relocated_departments']} | "
            f"{row['relocated_area_m2']:,.0f} | {row['relocated'] or '-'} | "
            f"{row['verified_by_enumeration']} |"
        )
    lines += ["", "## Solver notes", ""]
    for r in sset.results:
        s = r.solver
        lines.append(
            f"- **{r.scenario_id}** ({r.description}): {s.notes}; runtime {s.runtime_s:.2f} s; "
            f"bound={s.best_bound} gap={s.gap}; rounding bound={s.rounding_error_bound}. "
            f"Geometry issues: {len(r.geometry_issues)}."
        )
    lines += [
        "",
        "## Qualitative REL diagnostic (mean routed distance by class, metres)",
        "",
        "| Scenario | " + " | ".join(CLASSES) + " |",
        "|---|" + "---:|" * len(CLASSES),
    ]
    for sid in summary["scenario_id"]:
        sub = rel[rel["scenario_id"] == sid].set_index("closeness")["mean_distance_m"]
        cells = [f"{sub[c]:.1f}" if c in sub.index else "-" for c in CLASSES]
        lines.append(f"| {sid} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plant-config", type=Path, default=ROOT / "configs" / "plant_ff-slp-002.yaml")
    ap.add_argument("--opt-config", type=Path, default=ROOT / "configs" / "optimization.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "optimization")
    args = ap.parse_args(argv)

    plant = load_plant_config(args.plant_config)
    ds = generate_dataset(plant)
    opt = load_optimization_config(args.opt_config)
    sset = run_scenarios(ds, opt, BASELINE_LAYOUT_ID)
    full = sset.dataset_with_layouts(ds)
    report = validate_all(full)
    for issue in report.errors:
        print(f"ERROR [{issue.code}] {issue.message}")

    chosen = sset.selected_s3(opt.selected_relocation_budget)
    summary = _summary(sset)
    summary["selected"] = summary["scenario_id"] == (chosen.scenario_id if chosen else None)
    rel = rel_distance_by_class(ds, sset)
    args.out.mkdir(parents=True, exist_ok=True)
    summary.to_csv(args.out / "scenarios.csv", index=False, lineterminator="\n")
    rel.to_csv(args.out / "rel_diagnostic.csv", index=False, lineterminator="\n")
    pd.DataFrame([row.model_dump(mode="json") for r in sset.results for row in r.rows]).to_csv(
        args.out / "layouts.csv", index=False, lineterminator="\n"
    )
    pd.DataFrame([r.experiment.model_dump(mode="json") for r in sset.results]).to_json(
        args.out / "experiments.json", orient="records", indent=2
    )
    (args.out / "report.md").write_text(
        _report(
            sset,
            summary,
            rel,
            ds.provenance.dataset_id,
            plant.random_seed,
            chosen.scenario_id if chosen else None,
        ),
        encoding="utf-8",
    )
    infeasible = [r.scenario_id for r in sset.results if not r.feasible]
    print(f"Wrote optimization outputs to {args.out}; infeasible scenarios: {infeasible or 'none'}")
    return 0 if report.ok and not infeasible else 1


if __name__ == "__main__":
    sys.exit(main())
