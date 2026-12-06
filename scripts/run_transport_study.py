"""Vehicle travel study on FF-SLP-002: loaded + expected empty distance, and its optimum.

The handling-cost objective sees only loaded movement. This study adds the expected empty legs
(closed form from the data flows, ``flowforge.optimization.transport``), validates that estimate
against the SimPy simulation for every scenario layout, and solves two extra layouts that minimize
total vehicle metres per day: ``S5`` (no relocation limit) and ``S5-K<k>`` (the same relocation
limit as the selected S3 point). All inputs are SYNTHETIC (fictitious).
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
from flowforge.optimization.cpsat import solve_cpsat
from flowforge.optimization.objective import Assignment, assignment_rows
from flowforge.optimization.scenario_manager import run_scenarios
from flowforge.optimization.transport import build_vehicle_distance_model, vehicle_distance
from flowforge.simulation.experiment import run_experiment

ROOT = Path(__file__).resolve().parents[1]


def f(x: float, nd: int = 1) -> str:
    return "n/a" if x != x else f"{x:,.{nd}f}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "transport")
    ap.add_argument("--replications", type=int, default=None)
    args = ap.parse_args(argv)

    ds = generate_dataset(load_plant_config(ROOT / "configs" / "plant_ff-slp-002.yaml"))
    if validate_all(ds).errors:
        print("dataset validation errors; aborting", file=sys.stderr)
        return 1
    cfg = load_simulation_config(ROOT / "configs" / "simulation.yaml")
    if args.replications is not None:
        cfg = cfg.model_copy(update={"replications": args.replications})
    opt = load_optimization_config(ROOT / "configs" / "optimization.yaml")

    sset = run_scenarios(ds, opt, verify=False)
    chosen = sset.selected_s3(opt.selected_relocation_budget)
    budget = opt.selected_relocation_budget
    vmodel, w = build_vehicle_distance_model(ds, "L-S0")

    layouts: dict[str, Assignment] = {r.scenario_id: r.assignment for r in sset.results}
    extra_rows = []
    for sid, cap in (("S5", None), (f"S5-K{budget}", budget)):
        cs = solve_cpsat(
            vmodel,
            scale=opt.cost_scale,
            time_limit_s=opt.solver_time_limit_s,
            seed=opt.random_seed,
            max_relocations=cap,
        )
        if cs.assignment is None or cs.status != "OPTIMAL":
            raise RuntimeError(f"{sid}: CP-SAT status {cs.status}")
        layouts[sid] = cs.assignment
        extra_rows += list(assignment_rows(vmodel, cs.assignment, f"L-{sid}", sid))
    ds_all = sset.dataset_with_layouts(ds)
    ds_all = ds_all.model_copy(update={"layouts": ds_all.layouts + tuple(extra_rows)})
    sim_layouts = {sid: f"L-{sid}" for sid in layouts}

    out = run_experiment(ds_all, sim_layouts, cfg, "S0")
    summ = {(r["scenario_id"], r["metric"]): r for r in out.summary.to_dict("records")}
    paired = {(r["scenario_id"], r["metric"]): r for r in out.paired.to_dict("records")}
    rows = []
    for sid, a in layouts.items():
        vd = vehicle_distance(vmodel, w, a)
        handling = sset.model.evaluate(a)
        days = 1.0
        rows.append(
            {
                "scenario": sid,
                "relocated": " ".join(handling.relocated_departments) or "-",
                "handling_cost_per_day": handling.handling_cost_per_day,
                "loaded_m_pred": vd.loaded_m_per_day * days,
                "empty_m_pred": vd.empty_m_per_day * days,
                "total_m_pred": vd.total_m_per_day * days,
                "loaded_m_sim": summ[sid, "loaded_distance_m_per_day"]["mean"],
                "empty_m_sim": summ[sid, "empty_distance_m_per_day"]["mean"],
                "lead_time_h": summ[sid, "lead_time_h_mean"]["mean"],
                "lead_time_diff_h": paired[sid, "lead_time_h_mean"]["mean_diff"]
                if sid != "S0"
                else 0.0,
                "lead_time_diff_significant": bool(
                    paired[sid, "lead_time_h_mean"]["ci_excludes_zero"] if sid != "S0" else False
                ),
                "transporter_util": summ[sid, "transporter_utilization"]["mean"],
            }
        )
    df = pd.DataFrame(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out / "vehicle_distance.csv", index=False)
    lines = [
        "# Vehicle travel study: FF-SLP-002",
        "",
        "> SYNTHETIC (fictitious) data. Predicted = closed form from the data flows (loaded trips "
        "and expected empty legs); simulated = SimPy mean over replications. Total trips/day: "
        f"{w.trips_per_day:,.1f}.",
        "",
        "| Scenario | Relocated | Handling/day | Loaded m pred | Loaded m sim | Empty m pred | "
        "Empty m sim | Total m pred | Lead time h | Diff vs S0 h | Transporter util |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        star = "*" if r["lead_time_diff_significant"] else ""
        sel = " (selected S3)" if chosen and r["scenario"] == chosen.scenario_id else ""
        lines.append(
            f"| {r['scenario']}{sel} | {r['relocated']} | {f(r['handling_cost_per_day'])} | "
            f"{f(r['loaded_m_pred'], 0)} | {f(r['loaded_m_sim'], 0)} | {f(r['empty_m_pred'], 0)} | "
            f"{f(r['empty_m_sim'], 0)} | {f(r['total_m_pred'], 0)} | {f(r['lead_time_h'], 3)} | "
            f"{f(r['lead_time_diff_h'], 3)}{star} | {f(r['transporter_util'], 3)} |"
        )
    scale = df["loaded_m_sim"] / df["loaded_m_pred"]  # share of planned trips actually made
    raw = ((df["empty_m_pred"] - df["empty_m_sim"]) / df["empty_m_sim"]).abs()
    adj = ((df["empty_m_pred"] * scale - df["empty_m_sim"]) / df["empty_m_sim"]).abs()
    rank = df["empty_m_pred"].rank().corr(df["empty_m_sim"].rank())
    lines += [
        "",
        "The simulation makes fewer trips than planned because batches queued at D05/D06 do not "
        f"travel on (share of planned trips made: {scale.min():.1%} to {scale.max():.1%}).",
        f"Empty-distance estimate vs simulation over {len(df)} layouts: relative error "
        f"{raw.mean():.1%} (mean) as planned, {adj.mean():.1%} (mean, max {adj.max():.1%}) after "
        f"scaling by the share of trips made; rank correlation {rank:.3f}.",
    ]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote vehicle study to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
