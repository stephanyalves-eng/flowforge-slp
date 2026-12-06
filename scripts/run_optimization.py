"""Run scenarios S0-S3 (baseline, CRAFT, CP-SAT, low-disruption) and a weight-sensitivity table.

Writes CSV outputs and a Markdown report. Every number is computed from SYNTHETIC data under
unvalidated placeholder weights; nothing here is a measurement of a real plant.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from flowforge.core.config import load_optimization_config, load_plant_config, load_slp_config
from flowforge.data.generator import BASELINE_LAYOUT_ID, generate_dataset
from flowforge.data.ingestion import validate_all
from flowforge.optimization.scenario_manager import ScenarioSet, run_scenarios
from flowforge.optimization.sensitivity import weight_sensitivity

ROOT = Path(__file__).resolve().parents[1]
BETAS = (0.0, 0.5, 1.0, 2.0)
GAMMAS = (0.0, 0.25, 0.5, 1.0, 2.0)


def _summary(sset: ScenarioSet) -> pd.DataFrame:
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
                "objective_z": b.z_total,
                "z_handling": b.z_handling,
                "z_rel": b.z_rel,
                "z_relocation": b.z_relocation,
                "handling_cost_per_day": b.handling_cost_per_day,
                "rel_score": b.rel_score,
                "relocation_cost": b.relocation_cost,
                "relocated": " ".join(b.relocated_departments),
                "best_bound": s.best_bound,
                "gap": s.gap,
                "geometry_issues": len(r.geometry_issues),
            }
        )
    return pd.DataFrame(rows)


def _report(sset: ScenarioSet, sens: pd.DataFrame, dataset_id: str, seed: int) -> str:
    m = sset.model
    lines = [
        f"# Optimization report: {dataset_id}",
        "",
        f"> SYNTHETIC data (seed {seed}). Weights and cost assumptions are unvalidated "
        "placeholders. Nothing here measures a real plant.",
        "",
        f"Distance method: `{sset.distance_method}`. Weights: alpha={m.alpha}, beta={m.beta}, "
        f"gamma={m.gamma}; horizon {m.horizon_days:g} days; baseline handling cost "
        f"{m.handling_norm:,.0f} currency over the horizon.",
        "",
        "## Scenarios",
        "",
        "| Scenario | Method | Status | Claim | Z | Handling/day | Relocated | Verified |",
        "|---|---|---|---|---:|---:|---|---|",
    ]
    for r in sset.results:
        b, s = r.breakdown, r.solver
        lines.append(
            f"| {r.scenario_id} | {s.method} | {s.status} | {s.optimality_claim} | "
            f"{b.z_total:.4f} | {b.handling_cost_per_day:.1f} | "
            f"{', '.join(b.relocated_departments) or '-'} | {s.verified_by_enumeration} |"
        )
    lines += ["", "## Solver notes", ""]
    for r in sset.results:
        s = r.solver
        extra = (
            f" bound={s.best_bound:.6f} gap={s.gap:.2e}"
            if s.best_bound is not None and s.gap is not None
            else ""
        )
        lines.append(
            f"- **{r.scenario_id}** ({r.description}): {s.notes}; runtime {s.runtime_s:.2f} s;"
            f"{extra} rounding bound {s.rounding_error_bound}. "
            f"Geometry issues: {len(r.geometry_issues)}."
        )
    craft = sset.get("S1")
    lines += [
        "",
        "## CRAFT",
        "",
        f"Stop reason: {craft.solver.status}; accepted moves: {craft.solver.iterations}.",
    ]
    lines += [
        "",
        "## Weight sensitivity (alpha = 1; exhaustive optimum vs CRAFT)",
        "",
        "| beta | gamma | optimum Z | optimum relocates | CRAFT gap to optimum | CRAFT relocates |",
        "|---:|---:|---:|---|---:|---|",
    ]
    for _, row in sens.iterrows():
        lines.append(
            f"| {row['beta']:g} | {row['gamma']:g} | {row['optimal_objective']:.4f} | "
            f"{row['optimal_relocated'] or '-'} | {row['craft_gap_to_optimum']:.4f} | "
            f"{row['craft_relocated'] or '-'} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plant-config", type=Path, default=ROOT / "configs" / "plant_ff-slp-002.yaml")
    ap.add_argument("--opt-config", type=Path, default=ROOT / "configs" / "optimization.yaml")
    ap.add_argument("--slp-config", type=Path, default=ROOT / "configs" / "slp.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "optimization")
    args = ap.parse_args(argv)

    plant = load_plant_config(args.plant_config)
    ds = generate_dataset(plant)
    opt = load_optimization_config(args.opt_config)
    slp = load_slp_config(args.slp_config)

    sset = run_scenarios(ds, opt, slp, BASELINE_LAYOUT_ID)
    full = sset.dataset_with_layouts(ds)
    report = validate_all(full)
    for issue in report.errors:
        print(f"ERROR [{issue.code}] {issue.message}")

    rows = weight_sensitivity(sset.model, [1.0], BETAS, GAMMAS)
    sens = pd.DataFrame(
        [
            {
                "alpha": r.alpha,
                "beta": r.beta,
                "gamma": r.gamma,
                "optimal_objective": r.optimal_objective,
                "optimal_relocated": " ".join(r.optimal_relocated),
                "optimal_handling_cost_per_day": r.optimal_handling_cost_per_day,
                "craft_objective": r.craft_objective,
                "craft_relocated": " ".join(r.craft_relocated),
                "craft_gap_to_optimum": r.craft_gap_to_optimum,
                "same_layout_as_reference": r.same_layout_as_reference,
            }
            for r in rows
        ]
    )

    args.out.mkdir(parents=True, exist_ok=True)
    _summary(sset).to_csv(args.out / "scenarios.csv", index=False, lineterminator="\n")
    pd.DataFrame([row.model_dump(mode="json") for r in sset.results for row in r.rows]).to_csv(
        args.out / "layouts.csv", index=False, lineterminator="\n"
    )
    pd.DataFrame([r.experiment.model_dump(mode="json") for r in sset.results]).to_json(
        args.out / "experiments.json", orient="records", indent=2
    )
    sens.to_csv(args.out / "sensitivity.csv", index=False, lineterminator="\n")
    (args.out / "report.md").write_text(
        _report(sset, sens, ds.provenance.dataset_id, plant.random_seed), encoding="utf-8"
    )
    infeasible = [r.scenario_id for r in sset.results if not r.feasible]
    print(f"Wrote optimization outputs to {args.out}; infeasible scenarios: {infeasible or 'none'}")
    return 0 if report.ok and not infeasible else 1


if __name__ == "__main__":
    sys.exit(main())
