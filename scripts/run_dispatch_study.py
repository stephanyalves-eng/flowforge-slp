"""Dispatch and waiting-point policies for the transporter fleet on FF-SLP-002.

Four policies (dispatch x parking) are simulated on the same layouts with common random numbers:

* dispatch ``first_idle`` / ``nearest`` (idle vehicle with the shortest empty leg to the pickup);
* parking ``stay`` (wait where the last drop-off was) / ``home`` (return to a waiting point when no
  trip is waiting; the waiting points minimize the expected empty distance to the next pickup:
  p-median of the layout, weights from the flow data).

Policies are structural choices, not data values, so none is assumed best: the study reports their
effect and paired differences against ``first_idle`` + ``stay``. All inputs are SYNTHETIC.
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
from flowforge.optimization.scenario_manager import run_scenarios
from flowforge.simulation.experiment import _ci, run_experiment
from flowforge.simulation.model import SimOptions

ROOT = Path(__file__).resolve().parents[1]
METRICS = (
    "empty_distance_m_per_day",
    "lead_time_h_mean",
    "transporter_utilization",
    "transport_wait_h_mean",
    "transport_wait_share",
    "throughput_units_per_day",
)
POLICIES = {
    "first_idle/stay": SimOptions(dispatch="first_idle", parking="stay"),
    "nearest/stay": SimOptions(dispatch="nearest", parking="stay"),
    "first_idle/home": SimOptions(dispatch="first_idle", parking="home"),
    "nearest/home": SimOptions(dispatch="nearest", parking="home"),
    "nearest/stay+queue-nearest": SimOptions(dispatch="nearest", parking="stay", queue="nearest"),
    "first_idle/stay+queue-nearest": SimOptions(
        dispatch="first_idle", parking="stay", queue="nearest"
    ),
}
REFERENCE = "nearest/stay"  # the default policy


def f(x: float, nd: int = 3) -> str:
    return "n/a" if x != x else f"{x:,.{nd}f}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "processed" / "dispatch")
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
    names = ["S0", "S2"] + ([chosen.scenario_id] if chosen else [])
    ds_all = sset.dataset_with_layouts(ds)
    layouts = {n: sset.get(n).layout_id for n in names}

    reps = {
        p: run_experiment(ds_all, layouts, cfg, "S0", options=o).replications
        for p, o in POLICIES.items()
    }
    rows = []
    for sid in layouts:
        ref = reps[REFERENCE][reps[REFERENCE]["scenario_id"] == sid].set_index("replication")
        for pol, df in reps.items():
            cur = df[df["scenario_id"] == sid].set_index("replication")
            for m in METRICS:
                mean, _, lo, hi, _ = _ci(cur[m], cfg.confidence_level)
                dm, _, dlo, dhi, _ = _ci(cur[m] - ref[m], cfg.confidence_level)
                rows.append(
                    {
                        "scenario": sid,
                        "policy": pol,
                        "metric": m,
                        "mean": mean,
                        "ci_low": lo,
                        "ci_high": hi,
                        "diff_vs_reference": dm if pol != REFERENCE else 0.0,
                        "diff_ci_low": dlo if pol != REFERENCE else 0.0,
                        "diff_ci_high": dhi if pol != REFERENCE else 0.0,
                    }
                )
    out = pd.DataFrame(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(args.out / "policies.csv", index=False)
    lines = [
        "# Dispatch and waiting-point policies: FF-SLP-002",
        "",
        f"> SYNTHETIC (fictitious) data. {cfg.replications} replications, CRN, "
        f"{cfg.confidence_level:.0%} intervals. Differences are paired against `{REFERENCE}`; "
        "* = interval excludes 0.",
        "",
    ]
    for sid in layouts:
        lines += [
            f"## {sid}",
            "",
            "| Policy | " + " | ".join(METRICS) + " |",
            "|---|" + "---:|" * len(METRICS),
        ]
        for pol in POLICIES:
            cells = []
            for m in METRICS:
                r = out[(out.scenario == sid) & (out.policy == pol) & (out.metric == m)].iloc[0]
                star = "*" if pol != REFERENCE and (r.diff_ci_low > 0 or r.diff_ci_high < 0) else ""
                d = "" if pol == REFERENCE else f" ({f(r.diff_vs_reference)}{star})"
                cells.append(f"{f(r['mean'], 2 if 'm_per_day' in m else 3)}{d}")
            lines.append(f"| {pol} | " + " | ".join(cells) + " |")
        lines.append("")
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote dispatch study to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
