"""Simulate the optimization scenarios on FF-SLP-002 (SimPy, replications, CRN).

Inputs come only from the dataset: demand, routings, process/setup times, rework rates,
MTBF/MTTR, resource capacities, transporter speed and load/unload time, shift calendar and working
days. Each move takes load/unload + routed distance / speed and the vehicle returns empty over the
same distance, so the layout changes lead time, queues and transporter load.
All inputs are SYNTHETIC (fictitious).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from flowforge.core.config import (
    SimulationConfig,
    load_optimization_config,
    load_plant_config,
    load_simulation_config,
)
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import validate_all
from flowforge.optimization.scenario_manager import run_scenarios
from flowforge.simulation.experiment import ExperimentOutput, run_experiment
from flowforge.simulation.model import build_sim_inputs

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = "S0"
HEADLINE = (
    "throughput_units_per_day",
    "lead_time_h_mean",
    "queue_time_h_mean",
    "wip_units_mean",
    "batches_in_system_end",
    "transport_wait_h_mean",
    "transporter_utilization",
    "loaded_distance_m_per_day",
    "handling_cost_per_day",
)


def _fmt(x: float, nd: int = 3) -> str:
    return "n/a" if x != x else f"{x:,.{nd}f}"


def _section(
    title: str, cfg: SimulationConfig, out: ExperimentOutput, hours: float, horizon: float
) -> list[str]:
    lines = [
        f"## {title}",
        "",
        f"Working hours/day {hours:g} and horizon {horizon:g} h (from the plant data); "
        f"warm-up {cfg.warmup_h:g} h; {cfg.replications} replications; CRN "
        f"{'on' if cfg.common_random_numbers else 'off'}; {cfg.confidence_level:.0%} t-intervals.",
        "",
        "### Offered load (expected machine utilization if all demand were served)",
        "",
        "| Scenario | " + " | ".join(sorted(next(iter(out.offered_load.values())))) + " |",
        "|---|" + "---:|" * len(next(iter(out.offered_load.values()))),
    ]
    for sid, loads in out.offered_load.items():
        lines.append(f"| {sid} | " + " | ".join(f"{loads[d]:.2f}" for d in sorted(loads)) + " |")
    over = sorted({d for loads in out.offered_load.values() for d, v in loads.items() if v >= 1.0})
    lines += [
        "",
        (
            f"**Overloaded departments (offered load >= 1): {', '.join(over)}.** Queues there "
            "grow for the whole horizon; lead time, WIP and backlog depend on the horizon and "
            "do not describe a steady state."
            if over
            else "No department has offered load >= 1."
        ),
        "",
        "### Means and confidence intervals",
        "",
        "| Metric | " + " | ".join(out.offered_load) + " |",
        "|---|" + "---|" * len(out.offered_load),
    ]
    s = {(r["metric"], r["scenario_id"]): r for r in out.summary.to_dict("records")}
    for m in HEADLINE:
        cells = []
        for sid in out.offered_load:
            r = s[(m, sid)]
            cells.append(f"{_fmt(r['mean'])} [{_fmt(r['ci_low'])}, {_fmt(r['ci_high'])}]")
        lines.append(f"| {m} | " + " | ".join(cells) + " |")
    lines += [
        "",
        f"### Paired differences vs {out.reference} (same seeds; mean [CI]; * = CI excludes 0)",
        "",
        "| Metric | Scenario | Mean diff | CI | n |",
        "|---|---|---:|---|---:|",
    ]
    for pr in out.paired[out.paired["metric"].isin(HEADLINE)].to_dict("records"):
        star = "*" if pr["ci_excludes_zero"] else ""
        lines.append(
            f"| {pr['metric']} | {pr['scenario_id']} | {_fmt(pr['mean_diff'])}{star} | "
            f"[{_fmt(pr['ci_low'])}, {_fmt(pr['ci_high'])}] | {int(pr['n'])} |"
        )
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plant-config", type=Path, default=ROOT / "configs" / "plant_ff-slp-002.yaml")
    ap.add_argument("--opt-config", type=Path, default=ROOT / "configs" / "optimization.yaml")
    ap.add_argument("--sim-config", type=Path, default=ROOT / "configs" / "simulation.yaml")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "simulation")
    ap.add_argument("--replications", type=int, default=None, help="override (default: config)")
    args = ap.parse_args(argv)

    ds = generate_dataset(load_plant_config(args.plant_config))
    if validate_all(ds).errors:
        print("dataset validation errors; aborting", file=sys.stderr)
        return 1
    cfg = load_simulation_config(args.sim_config)
    if args.replications is not None:
        cfg = cfg.model_copy(update={"replications": args.replications})

    opt_set = run_scenarios(ds, load_optimization_config(args.opt_config), verify=False)
    ds_all = opt_set.dataset_with_layouts(ds)
    layouts = {r.scenario_id: r.layout_id for r in opt_set.results}

    out = run_experiment(ds_all, layouts, cfg, REFERENCE)
    inp = build_sim_inputs(ds_all, layouts[REFERENCE], cfg)

    args.out.mkdir(parents=True, exist_ok=True)
    out.replications.to_csv(args.out / "replications.csv", index=False)
    out.summary.to_csv(args.out / "summary.csv", index=False)
    out.paired.to_csv(args.out / "paired.csv", index=False)
    pd.DataFrame([r.model_dump() for r in out.results]).to_csv(
        args.out / "results.csv", index=False
    )
    (args.out / "experiments.json").write_text(
        json.dumps([e.model_dump(mode="json") for e in out.experiments], indent=2, sort_keys=True),
        encoding="utf-8",
    )
    precision = {
        r["metric"]: float(r["rel_half_width"])
        for r in out.summary.to_dict("records")
        if r["scenario_id"] == REFERENCE
    }
    lines = [
        "# Simulation report: FF-SLP-002 scenarios",
        "",
        "> SYNTHETIC (fictitious) data. Only dataset information is used: transport speed and "
        "load/unload time are dataset values (also fictitious); the data has no process-time "
        "variability, so process times are deterministic. Randomness comes from Poisson "
        "demand, machine failures (MTBF/MTTR) and rework.",
        "",
        "Handling cost per day of each layout in the optimization (planned): "
        + ", ".join(
            f"{r.scenario_id}={r.breakdown.handling_cost_per_day:,.1f}" for r in opt_set.results
        ),
        "",
        *_section("Results", cfg, out, inp.working_hours_per_day, inp.horizon_h),
        "",
        "Precision (S0 relative CI half-width): "
        + ", ".join(
            f"{m} {precision[m]:.1%}"
            for m in HEADLINE
            if m in precision and precision[m] == precision[m]
        ),
    ]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote simulation outputs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
