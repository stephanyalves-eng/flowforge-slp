"""Bottleneck study and scenario S4 (demand sensitivity) on FF-SLP-002, from the data only.

Part A: identify the bottleneck (offered load, simulated utilization, queue waits), then add
machines one at a time to the department with the highest offered load until every offered load is
below 1 (the stability condition); each step is simulated. Added machines are HYPOTHETICAL copies.
Part B (S4): demand scenarios are the family demand ranges declared in the data (all low, all
high, one family at a bound); layouts are re-optimized and the nominal S2 layout is cross-evaluated.
All inputs are SYNTHETIC (fictitious).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from flowforge.core.config import (
    load_optimization_config,
    load_plant_config,
    load_simulation_config,
)
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import validate_all
from flowforge.optimization.cost_sensitivity import cost_scenarios, cost_sensitivity
from flowforge.optimization.demand_sensitivity import (
    demand_scenarios,
    demand_sensitivity,
    set_demand,
)
from flowforge.optimization.scenario_manager import run_scenarios
from flowforge.simulation.experiment import ExperimentOutput, run_experiment
from flowforge.simulation.model import build_sim_inputs, offered_load
from flowforge.simulation.whatif import add_machines, capacity_ladder

ROOT = Path(__file__).resolve().parents[1]
HEAD = (
    "throughput_units_per_day",
    "lead_time_h_mean",
    "queue_time_h_mean",
    "wip_units_mean",
    "batches_in_system_end",
    "transporter_utilization",
    "handling_cost_per_day",
)


def f(x: float, nd: int = 3) -> str:
    return "n/a" if x != x else f"{x:,.{nd}f}"


def stat(out: ExperimentOutput, scenario: str, metric: str, col: str = "mean") -> float:
    row = out.summary[(out.summary["scenario_id"] == scenario) & (out.summary["metric"] == metric)]
    return float(row[col].iloc[0])


def cell(out: ExperimentOutput, scenario: str, metric: str) -> str:
    m, lo, hi = (stat(out, scenario, metric, c) for c in ("mean", "ci_low", "ci_high"))
    return f"{f(m)} [{f(lo)}, {f(hi)}]"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "bottleneck_s4")
    ap.add_argument("--replications", type=int, default=None)
    args = ap.parse_args(argv)

    plant = load_plant_config(ROOT / "configs" / "plant_ff-slp-002.yaml")
    ds = generate_dataset(plant)
    if validate_all(ds).errors:
        print("dataset validation errors; aborting", file=sys.stderr)
        return 1
    cfg = load_simulation_config(ROOT / "configs" / "simulation.yaml")
    if args.replications is not None:
        cfg = cfg.model_copy(update={"replications": args.replications})
    opt = load_optimization_config(ROOT / "configs" / "optimization.yaml")

    sset = run_scenarios(ds, opt, verify=False)
    ds_all = sset.dataset_with_layouts(ds)
    pair = {"S0": "L-S0", "S2": "L-S2"}
    args.out.mkdir(parents=True, exist_ok=True)
    inp0 = build_sim_inputs(ds_all, "L-S0", cfg)
    lines = [
        "# Bottleneck and S4 report: FF-SLP-002",
        "",
        "> SYNTHETIC (fictitious) data. Only dataset information is used. Added machines are "
        "HYPOTHETICAL copies of existing ones (ids `WHATIF-*`). Transport speed and load/unload "
        "time are (fictitious) dataset values, so layouts change times as well as distance.",
        "",
        f"Calendar from the plant data: {inp0.working_hours_per_day:g} working h/day, horizon "
        f"{inp0.horizon_h:g} h; {cfg.replications} replications; CRN; "
        f"{cfg.confidence_level:.0%} t-intervals.",
        "",
        "## A. Bottleneck",
        "",
    ]

    # ---- A1 identification
    asis = run_experiment(ds_all, pair, cfg, "S0")
    ident = pd.DataFrame(
        [
            {
                "department": d,
                "offered_load": asis.offered_load["S0"][d],
                "machine_utilization": stat(asis, "S0", f"machine_utilization_{d}"),
                "queue_wait_h": stat(asis, "S0", f"queue_wait_h_mean_{d}"),
            }
            for d in sorted(asis.offered_load["S0"])
        ]
    )
    ident.to_csv(args.out / "bottleneck_identification.csv", index=False)
    lines += [
        "### A1. Where does the queue form? (as-is data)",
        "",
        "| Dept | Offered load | Simulated utilization | Mean queue wait per step (h) |",
        "|---|---:|---:|---:|",
    ]
    for r in ident.to_dict("records"):
        lines.append(
            f"| {r['department']} | {f(r['offered_load'], 2)} | {f(r['machine_utilization'])} "
            f"| {f(r['queue_wait_h'])} |"
        )
    lines.append("")

    # ---- A2 capacity ladder
    ladder = capacity_ladder(ds_all, "L-S0", cfg)
    lines += [
        "### A2. Capacity ladder (add one machine to the most loaded department until all "
        "offered loads are < 1)",
        "",
        "| Step | Added | Extra machines | Max offered load | Throughput un/day | Lead time h "
        "| Queue time h | Batches left | Handling/day S0 | Handling/day S2 |",
        "|---:|---|---|---:|---|---|---|---|---|---|",
    ]
    ladder_rows = []
    for st in ladder:
        out = run_experiment(add_machines(ds_all, st.extra_machines), pair, cfg, "S0")
        out.replications.assign(step=st.step).to_csv(
            args.out / f"ladder_step{st.step}_replications.csv", index=False
        )
        out.paired.assign(step=st.step).to_csv(
            args.out / f"ladder_step{st.step}_paired.csv", index=False
        )
        lines.append(
            f"| {st.step} | {st.added_department or '-'} | "
            f"{', '.join(f'{d}+{n}' for d, n in sorted(st.extra_machines.items())) or '-'} | "
            f"{st.max_load:.2f} | {cell(out, 'S0', 'throughput_units_per_day')} | "
            f"{cell(out, 'S0', 'lead_time_h_mean')} | {cell(out, 'S0', 'queue_time_h_mean')} | "
            f"{cell(out, 'S0', 'batches_in_system_end')} | "
            f"{cell(out, 'S0', 'handling_cost_per_day')} | "
            f"{cell(out, 'S2', 'handling_cost_per_day')} |"
        )
        ladder_rows.append(
            {
                "step": st.step,
                "added": st.added_department,
                "max_load": st.max_load,
                **{f"{m}_S0": stat(out, "S0", m) for m in HEAD},
                **{f"{m}_S2": stat(out, "S2", m) for m in HEAD},
            }
        )
    pd.DataFrame(ladder_rows).to_csv(args.out / "ladder_summary.csv", index=False)
    final = ladder[-1]
    last = run_experiment(add_machines(ds_all, final.extra_machines), pair, cfg, "S0")
    lines += [
        "",
        "Paired differences S2 - S0 at the last (stable) step:",
        "",
        "| Metric | Diff | CI | CI excludes 0 |",
        "|---|---:|---|---|",
    ]
    for r in last.paired.to_dict("records"):
        if r["metric"] in HEAD:
            lines.append(
                f"| {r['metric']} | {f(r['mean_diff'])} | [{f(r['ci_low'])}, {f(r['ci_high'])}] | "
                f"{'yes' if r['ci_excludes_zero'] else 'no'} |"
            )
    lines.append("")

    # ---- B. S4
    scenarios = demand_scenarios(ds, plant.families)
    s2 = sset.get("S2")
    rows_s4 = demand_sensitivity(ds, opt, scenarios, s2.assignment)
    s4 = pd.DataFrame(
        [
            {
                "scenario": r.scenario_id,
                "total_demand": r.total_demand_units_per_day,
                "baseline_handling_per_day": r.baseline_handling_cost_per_day,
                "nominal_s2_handling_per_day": r.nominal_s2_handling_cost_per_day,
                "reopt_handling_per_day": r.reopt_handling_cost_per_day,
                "regret_per_day": r.nominal_s2_regret_per_day,
                "reopt_relocated": " ".join(r.reopt_relocated) or "-",
                "same_layout_as_nominal_s2": r.reopt_assignment == s2.assignment,
            }
            for r in rows_s4
        ]
    )
    s4.to_csv(args.out / "s4_optimization.csv", index=False)
    lines += [
        "## B. S4 demand sensitivity (scenarios = family demand ranges declared in the data)",
        "",
        "| Scenario | Total demand un/day | Baseline cost/day | Nominal S2 cost/day | "
        "Re-optimized cost/day | Regret/day | Same layout as S2 |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in s4.to_dict("records"):
        lines.append(
            f"| {r['scenario']} | {f(r['total_demand'], 0)} | "
            f"{f(r['baseline_handling_per_day'], 1)} | {f(r['nominal_s2_handling_per_day'], 1)} | "
            f"{f(r['reopt_handling_per_day'], 1)} | {f(r['regret_per_day'], 2)} | "
            f"{'yes' if r['same_layout_as_nominal_s2'] else 'NO'} |"
        )
    lines += [
        "",
        "### Simulated effect (as-is capacity; S0 and S2 layouts)",
        "",
        "| Scenario | Max offered load | Throughput un/day | Lead time h | Batches left |",
        "|---|---:|---|---|---|",
    ]
    sim_rows = []
    for sid, demand in scenarios.items():
        scaled = set_demand(ds_all, demand)
        out = run_experiment(scaled, pair, cfg, "S0")
        lines.append(
            f"| {sid} | {max(out.offered_load['S0'].values()):.2f} | "
            f"{cell(out, 'S0', 'throughput_units_per_day')} | "
            f"{cell(out, 'S0', 'lead_time_h_mean')} | "
            f"{cell(out, 'S0', 'batches_in_system_end')} |"
        )
        for rec in out.summary.to_dict("records"):
            if rec["metric"] in HEAD:
                sim_rows.append({"demand_scenario": sid, **rec})
    pd.DataFrame(sim_rows).to_csv(args.out / "s4_simulation_summary.csv", index=False)
    # ---- C. cost sensitivity (unit-cost ranges declared in the data)
    chosen = sset.selected_s3(opt.selected_relocation_budget)
    named = {"S2": s2.assignment}
    if chosen is not None:
        named[chosen.scenario_id] = chosen.assignment
    budget = opt.selected_relocation_budget
    limit = (chosen.scenario_id, budget) if chosen and budget is not None else None
    crows = cost_sensitivity(
        ds,
        opt,
        cost_scenarios(ds, plant.families),
        named,
        limited=limit,
    )
    cdf = pd.DataFrame(
        [
            {
                "scenario": cr.scenario_id,
                "baseline_cost_per_day": cr.baseline_cost_per_day,
                "reopt_cost_per_day": cr.reopt_cost_per_day,
                "reopt_relocated": " ".join(cr.reopt_relocated) or "-",
                **{f"{k}_cost_per_day": v for k, v in cr.layout_cost_per_day.items()},
                **{f"{k}_regret_per_day": v for k, v in cr.layout_regret_per_day.items()},
                "limited_cost_per_day": cr.limited_cost_per_day,
                "limited_regret_per_day": cr.limited_layout_regret_per_day,
                "limited_same_layout": (
                    cr.limited_assignment == named[limit[0]] if limit else None
                ),
            }
            for cr in crows
        ]
    )
    cdf.to_csv(args.out / "s4_cost_optimization.csv", index=False)
    names = list(named)
    lines += [
        "",
        "## C. Cost sensitivity (scenarios = unit-cost ranges declared in the data)",
        "",
        "| Scenario | Baseline cost/day | Re-optimized cost/day | "
        + " | ".join(f"{k} regret/day" for k in names)
        + (f" | {limit[0]} vs best <= {limit[1]} moves (regret, same layout) |" if limit else " |"),
        "|---|---:|---:|" + "---:|" * len(names) + ("---|" if limit else ""),
    ]
    for cr in crows:
        lines.append(
            f"| {cr.scenario_id} | {f(cr.baseline_cost_per_day, 1)} | "
            f"{f(cr.reopt_cost_per_day, 1)} | "
            + " | ".join(f(cr.layout_regret_per_day[k], 2) for k in names)
            + (
                f" | {f(cr.limited_layout_regret_per_day or 0.0, 2)}, "
                f"{'yes' if cr.limited_assignment == named[limit[0]] else 'NO'} |"
                if limit
                else " |"
            )
        )
    lines.append("")
    nominal_load = max(offered_load(inp0).values())
    lines += ["", f"Nominal demand: max offered load {nominal_load:.2f}."]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote bottleneck/S4 outputs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
