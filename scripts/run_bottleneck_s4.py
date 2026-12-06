"""Bottleneck what-if study and scenario S4 (demand sensitivity) on FF-SLP-002.

Part A: identify the bottleneck from offered load, simulated utilization and queue waits, then
re-run S0/S2/S3 with HYPOTHETICAL extra machines (copies of the dataset; the data is unchanged).
Part B (S4): scale demand, re-optimize, cross-evaluate the nominal S2 layout and simulate.
All inputs are SYNTHETIC; stochastic and transport parameters are unvalidated placeholders.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from flowforge.core.config import (
    SimulationConfig,
    load_optimization_config,
    load_plant_config,
    load_simulation_config,
    load_slp_config,
)
from flowforge.core.schemas import LayoutAssignment
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import validate_all
from flowforge.optimization.demand_sensitivity import demand_sensitivity, scale_demand
from flowforge.optimization.objective import build_cost_model
from flowforge.optimization.scenario_manager import run_scenarios
from flowforge.simulation.experiment import ExperimentOutput, run_experiment
from flowforge.simulation.model import build_sim_inputs
from flowforge.simulation.whatif import add_machines, required_extra_machines

ROOT = Path(__file__).resolve().parents[1]
FACTORS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.5)  # optimization table
SIM_FACTORS = (0.8, 1.0, 1.2)  # factors that are also simulated
TARGET_UTILIZATION = 0.85
HEAD = (
    "throughput_units_per_day",
    "lead_time_h_mean",
    "queue_time_h_mean",
    "wip_units_mean",
    "batches_in_system_end",
    "loaded_distance_m_per_day",
    "handling_cost_per_day",
)


def three_shift(cfg: SimulationConfig) -> SimulationConfig:
    days = cfg.horizon_h / cfg.working_hours_per_day
    return cfg.model_copy(update={"working_hours_per_day": 24.0, "horizon_h": days * 24.0})


def f(x: float, nd: int = 3) -> str:
    return "n/a" if x != x else f"{x:,.{nd}f}"


def means_table(out: ExperimentOutput, metrics: tuple[str, ...] = HEAD) -> list[str]:
    ids = list(out.offered_load)
    s = {(r["metric"], r["scenario_id"]): r for r in out.summary.to_dict("records")}
    lines = ["| Metric | " + " | ".join(ids) + " |", "|---|" + "---|" * len(ids)]
    for m in metrics:
        cells = [
            f"{f(s[m, i]['mean'])} [{f(s[m, i]['ci_low'])}, {f(s[m, i]['ci_high'])}]" for i in ids
        ]
        lines.append(f"| {m} | " + " | ".join(cells) + " |")
    return lines


def paired_table(out: ExperimentOutput, metrics: tuple[str, ...] = HEAD) -> list[str]:
    lines = [
        f"| Metric | Scenario | Diff vs {out.reference} | CI | CI excludes 0 |",
        "|---|---|---:|---|---|",
    ]
    for r in out.paired.to_dict("records"):
        if r["metric"] in metrics:
            lines.append(
                f"| {r['metric']} | {r['scenario_id']} | {f(r['mean_diff'])} | "
                f"[{f(r['ci_low'])}, {f(r['ci_high'])}] | "
                f"{'yes' if r['ci_excludes_zero'] else 'no'} |"
            )
    return lines


def mean_of(out: ExperimentOutput, scenario: str, metric: str) -> float:
    row = out.summary[(out.summary["scenario_id"] == scenario) & (out.summary["metric"] == metric)]
    return float(row["mean"].iloc[0])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "bottleneck_s4")
    ap.add_argument("--replications", type=int, default=None)
    ap.add_argument("--factors", type=float, nargs="*", default=list(FACTORS))
    args = ap.parse_args(argv)

    ds = generate_dataset(load_plant_config(ROOT / "configs" / "plant_ff-slp-002.yaml"))
    if validate_all(ds).errors:
        print("dataset validation errors; aborting", file=sys.stderr)
        return 1
    cfg = load_simulation_config(ROOT / "configs" / "simulation.yaml")
    if args.replications is not None:
        cfg = cfg.model_copy(update={"replications": args.replications})
    opt = load_optimization_config(ROOT / "configs" / "optimization.yaml")
    slp = load_slp_config(ROOT / "configs" / "slp.yaml")

    sset = run_scenarios(ds, opt, slp, verify=False)
    ds_all = sset.dataset_with_layouts(ds)
    layouts = {r.scenario_id: r.layout_id for r in sset.results if r.scenario_id != "S1"}
    args.out.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Bottleneck and S4 report: FF-SLP-002",
        "",
        "> SYNTHETIC data; transport, variability and calendar parameters are unvalidated "
        "placeholders. Added machines are HYPOTHETICAL what-if copies, not data.",
        "",
        "## A. Bottleneck",
        "",
    ]

    # ---- A1 identification (as-is, base calendar)
    asis = run_experiment(ds_all, layouts, cfg, "S0")
    depts = sorted(asis.offered_load["S0"])
    rows = []
    for d in depts:
        rows.append(
            {
                "department": d,
                "offered_load": asis.offered_load["S0"][d],
                "machine_utilization": mean_of(asis, "S0", f"machine_utilization_{d}"),
                "queue_wait_h": mean_of(asis, "S0", f"queue_wait_h_mean_{d}"),
            }
        )
    ident = pd.DataFrame(rows)
    ident.to_csv(args.out / "bottleneck_identification.csv", index=False)
    lines += [
        "### A1. Where does the queue form? (as-is data, base calendar, S0 layout)",
        "",
        "| Dept | Offered load | Simulated machine utilization | Mean queue wait per step (h) |",
        "|---|---:|---:|---:|",
    ]
    for r in ident.to_dict("records"):
        lines.append(
            f"| {r['department']} | {f(r['offered_load'], 2)} | {f(r['machine_utilization'], 3)} "
            f"| {f(r['queue_wait_h'], 3)} |"
        )
    lines += ["", *means_table(asis), ""]

    # ---- A2 what-if capacity
    inputs0 = build_sim_inputs(ds_all, layouts["S0"], cfg)
    extra = required_extra_machines(inputs0, cfg, TARGET_UTILIZATION)
    relieved_ds = add_machines(ds_all, extra)
    relieved = run_experiment(relieved_ds, layouts, cfg, "S0")
    lines += [
        f"### A2. What if capacity matched demand? (hypothetical +{extra}, target utilization "
        f"<= {TARGET_UTILIZATION:.0%})",
        "",
        "Offered load after the change: "
        + ", ".join(f"{d} {v:.2f}" for d, v in sorted(relieved.offered_load["S0"].items())),
        "",
        *means_table(relieved),
        "",
        "Paired differences vs S0 with relieved capacity:",
        "",
        *paired_table(relieved),
        "",
    ]
    for tag, out in (("asis", asis), ("relieved", relieved)):
        out.replications.to_csv(args.out / f"bottleneck_{tag}_replications.csv", index=False)
        out.summary.to_csv(args.out / f"bottleneck_{tag}_summary.csv", index=False)
        out.paired.to_csv(args.out / f"bottleneck_{tag}_paired.csv", index=False)

    # ---- B. S4 demand sensitivity
    base_model = build_cost_model(ds, "L-S0", opt, slp)
    slot_ids, dept_ids = base_model.slot_ids, base_model.department_ids
    nominal = sset.get("S2").assignment
    rows_s4 = demand_sensitivity(ds, opt, slp, args.factors, nominal)
    s4 = pd.DataFrame(
        [
            {
                "factor": row.factor,
                "baseline_handling_cost_per_day": row.baseline_handling_cost_per_day,
                "reopt_handling_cost_per_day": row.reopt_handling_cost_per_day,
                "reopt_relocated": " ".join(row.reopt_relocated) or "-",
                "reopt_z": row.reopt_z,
                "nominal_s2_z": row.nominal_s2_z,
                "nominal_s2_regret": row.nominal_s2_regret,
                "baseline_z": row.baseline_z,
            }
            for row in rows_s4
        ]
    )
    s4.to_csv(args.out / "s4_optimization.csv", index=False)
    lines += [
        "## B. S4 demand sensitivity",
        "",
        "Demand and flow volumes are scaled together; geometry, routing, weights, horizon and "
        "relocation cost per m2 are unchanged. Z is normalized by each factor's own baseline "
        "handling cost, so Z is not comparable across factors; handling cost per day is.",
        "",
        "| Factor | Baseline handling/day | Re-optimized handling/day | Re-optimized relocates | "
        "Z (re-opt) | Z (nominal S2) | Regret of nominal S2 |",
        "|---:|---:|---:|---|---:|---:|---:|",
    ]
    for row in rows_s4:
        lines.append(
            f"| {row.factor:g} | {f(row.baseline_handling_cost_per_day, 1)} | "
            f"{f(row.reopt_handling_cost_per_day, 1)} | {' '.join(row.reopt_relocated) or '-'} | "
            f"{f(row.reopt_z, 4)} | {f(row.nominal_s2_z, 4)} | {f(row.nominal_s2_regret, 4)} |"
        )
    lines.append("")

    sim_rows = []
    for tag, c in (("base calendar (2x8 h)", cfg), ("3-shift calendar (3x8 h)", three_shift(cfg))):
        lines += [f"### Simulated effect of demand ({tag})", ""]
        for row in (x for x in rows_s4 if x.factor in SIM_FACTORS):
            scaled = scale_demand(ds, row.factor)
            extra_rows = tuple(
                LayoutAssignment(
                    layout_id="L-S4R", scenario_id="S4R", department_id=d, slot_id=slot_ids[k]
                )
                for d, k in zip(dept_ids, row.reopt_assignment, strict=True)
            )
            nominal_rows = tuple(a for a in ds_all.layouts if a.layout_id in ("L-S0", "L-S2"))
            scaled = scaled.model_copy(
                update={"layouts": tuple(a for a in nominal_rows) + extra_rows}
            )
            out = run_experiment(scaled, {"S0": "L-S0", "S2": "L-S2", "S4R": "L-S4R"}, c, "S0")
            load = max(out.offered_load["S0"].values())
            lines += [
                f"**Demand x{row.factor:g}** (max offered load {load:.2f}); S4R = layout "
                f"re-optimized for this demand",
                "",
                *means_table(out),
                "",
            ]
            for rec in out.summary.to_dict("records"):
                if rec["metric"] in HEAD:
                    sim_rows.append({"calendar": tag, "factor": row.factor, **rec})
    pd.DataFrame(sim_rows).to_csv(args.out / "s4_simulation_summary.csv", index=False)
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote bottleneck/S4 outputs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
