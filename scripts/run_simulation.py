"""Simulate the optimization scenarios S0-S3 on FF-SLP-002 (SimPy, replications, CRN).

Layouts come from the Phase 3 optimization scenarios (same configs). Two calendars are run and
labelled: the declared base calendar (2 shifts x 8 h) and a 3-shift sensitivity calendar. All
inputs are SYNTHETIC; stochastic parameters and transport speeds are unvalidated placeholders.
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
    load_slp_config,
)
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import validate_all
from flowforge.optimization.scenario_manager import run_scenarios
from flowforge.simulation.experiment import ExperimentOutput, run_experiment

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = "S0"
HEADLINE = (
    "throughput_units_per_day",
    "lead_time_h_mean",
    "queue_time_h_mean",
    "wip_units_mean",
    "batches_in_system_end",
    "loaded_distance_m_per_day",
    "handling_cost_per_day",
    "transporter_utilization",
)


def three_shift(cfg: SimulationConfig) -> SimulationConfig:
    """Same 20 working days, 24 working hours per day (declared alternative calendar)."""
    days = cfg.horizon_h / cfg.working_hours_per_day
    return cfg.model_copy(update={"working_hours_per_day": 24.0, "horizon_h": days * 24.0})


def _fmt(x: float, nd: int = 3) -> str:
    return "n/a" if x != x else f"{x:,.{nd}f}"


def _section(title: str, cfg: SimulationConfig, out: ExperimentOutput) -> list[str]:
    lines = [
        f"## {title}",
        "",
        f"Working hours/day {cfg.working_hours_per_day:g}; horizon {cfg.horizon_h:g} h; "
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
    ap.add_argument("--slp-config", type=Path, default=ROOT / "configs" / "slp.yaml")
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

    opt_set = run_scenarios(
        ds,
        load_optimization_config(args.opt_config),
        load_slp_config(args.slp_config),
        verify=False,
    )
    ds_all = opt_set.dataset_with_layouts(ds)
    layouts = {r.scenario_id: r.layout_id for r in opt_set.results}

    base = run_experiment(ds_all, layouts, cfg, REFERENCE)
    alt_cfg = three_shift(cfg)
    alt = run_experiment(ds_all, layouts, alt_cfg, REFERENCE)

    args.out.mkdir(parents=True, exist_ok=True)
    for tag, out in (("base", base), ("three_shift", alt)):
        out.replications.to_csv(args.out / f"replications_{tag}.csv", index=False)
        out.summary.to_csv(args.out / f"summary_{tag}.csv", index=False)
        out.paired.to_csv(args.out / f"paired_{tag}.csv", index=False)
        pd.DataFrame([r.model_dump() for r in out.results]).to_csv(
            args.out / f"results_{tag}.csv", index=False
        )
    (args.out / "experiments.json").write_text(
        json.dumps(
            {
                tag: [e.model_dump(mode="json") for e in out.experiments]
                for tag, out in (("base", base), ("three_shift", alt))
            },
            indent=2,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    lines = [
        "# Simulation report: FF-SLP-002 scenarios S0-S3",
        "",
        "> SYNTHETIC data. Transport speed, load/unload time, process-time variability and "
        "calendars are unvalidated placeholders. Differences below are properties of this model, "
        "not measurements of a real plant.",
        "",
        "Layout objective values (Phase 3, Z): "
        + ", ".join(f"{r.scenario_id}={r.breakdown.z_total:.4f}" for r in opt_set.results),
        "",
        *_section("Base calendar (2 shifts x 8 h)", cfg, base),
        "",
        *_section("Sensitivity calendar (3 shifts x 8 h)", alt_cfg, alt),
    ]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote simulation outputs to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
