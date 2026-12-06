"""Replicated experiments: scenarios x replications, confidence intervals, paired differences.

Replications are independent (seeds spawned from ``base_seed`` with ``SeedSequence``). With
common random numbers the same replication seed is used in every scenario, so differences between
scenarios are paired. Confidence intervals are Student-t intervals over replication means; nothing
is smoothed, filtered or imputed. Metrics that are undefined in a replication (for example the mean
lead time when no batch completed) are NaN and excluded, with ``n`` reporting how many were used.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Mapping
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy import stats

import flowforge
from flowforge.core.config import SimulationConfig
from flowforge.core.provenance import config_hash
from flowforge.core.schemas import Experiment, FlowForgeDataset, SimulationResult
from flowforge.geometry.routing import RoutingNetwork
from flowforge.simulation.model import (
    ReplicationOutput,
    SimInputs,
    SimOptions,
    build_sim_inputs,
    offered_load,
    simulate_replication,
)

KEY_METRICS = (
    "throughput_units_per_day",
    "lead_time_h_mean",
    "cycle_time_h_mean",
    "queue_time_h_mean",
    "transit_time_h_mean",
    "transport_wait_h_mean",
    "transport_wait_share",
    "wip_units_mean",
    "batches_in_system_end",
    "transporter_utilization",
    "transporter_downtime_share",
    "empty_distance_m_per_day",
    "loaded_distance_m_per_day",
    "handling_cost_per_day",
)


def replication_seeds(base_seed: int, n: int) -> tuple[int, ...]:
    """Independent, reproducible seeds for ``n`` replications."""
    children = np.random.SeedSequence(base_seed).spawn(n)
    return tuple(int(c.generate_state(1, dtype=np.uint64)[0] >> 1) for c in children)


def scenario_seed(seed: int, scenario_id: str, crn: bool) -> int:
    """Seed actually used by a scenario: shared with CRN, scenario specific without."""
    if crn:
        return seed
    return int(
        np.random.SeedSequence([seed, zlib.crc32(scenario_id.encode())]).generate_state(1)[0]
    )


@dataclass(frozen=True)
class ExperimentOutput:
    replications: pd.DataFrame  # one row per (scenario, replication)
    summary: pd.DataFrame  # mean, sd, CI per scenario and metric
    paired: pd.DataFrame  # difference vs the reference scenario, per metric
    offered_load: dict[str, dict[str, float]]  # scenario -> department -> expected utilization
    experiments: tuple[Experiment, ...]
    results: tuple[SimulationResult, ...]
    reference: str


def _ci(x: pd.Series, level: float) -> tuple[float, float, float, float, int]:
    v = x.dropna().to_numpy(dtype=float)
    n = len(v)
    if n == 0:
        return (math.nan,) * 4 + (0,)
    mean = float(v.mean())
    if n < 2:
        return mean, math.nan, math.nan, math.nan, n
    sd = float(v.std(ddof=1))
    half = float(stats.t.ppf(0.5 + level / 2.0, n - 1)) * sd / math.sqrt(n)
    return mean, sd, mean - half, mean + half, n


def summarise(reps: pd.DataFrame, metrics: list[str], level: float) -> pd.DataFrame:
    rows = []
    for sid, g in reps.groupby("scenario_id", sort=True):
        for m in metrics:
            mean, sd, lo, hi, n = _ci(g[m], level)
            rel = abs((hi - mean) / mean) if n > 1 and mean not in (0.0,) else math.nan
            rows.append(
                {
                    "scenario_id": sid,
                    "metric": m,
                    "n": n,
                    "mean": mean,
                    "sd": sd,
                    "ci_low": lo,
                    "ci_high": hi,
                    "rel_half_width": rel,
                }
            )
    return pd.DataFrame(rows)


def paired_differences(
    reps: pd.DataFrame, metrics: list[str], reference: str, level: float
) -> pd.DataFrame:
    ref = reps[reps["scenario_id"] == reference].set_index("replication")
    rows = []
    for sid, g in reps.groupby("scenario_id", sort=True):
        if sid == reference:
            continue
        g = g.set_index("replication")
        for m in metrics:
            diff = (g[m] - ref[m]).dropna()
            mean, sd, lo, hi, n = _ci(diff, level)
            rows.append(
                {
                    "scenario_id": sid,
                    "reference": reference,
                    "metric": m,
                    "n": n,
                    "mean_diff": mean,
                    "sd_diff": sd,
                    "ci_low": lo,
                    "ci_high": hi,
                    "ci_excludes_zero": bool(n > 1 and (lo > 0 or hi < 0)),
                }
            )
    return pd.DataFrame(rows)


def run_experiment(
    ds: FlowForgeDataset,
    layouts: Mapping[str, str],
    cfg: SimulationConfig,
    reference: str,
    routing: RoutingNetwork | None = None,
    options: SimOptions | None = None,
) -> ExperimentOutput:
    """Simulate every scenario (scenario_id -> layout_id) for all replications."""
    if reference not in layouts:
        raise ValueError(f"reference scenario {reference!r} not in layouts")
    net = routing or RoutingNetwork(ds.plant, ds.slots)
    seeds = replication_seeds(cfg.base_seed, cfg.replications)
    rows: list[dict[str, float | int | str]] = []
    loads: dict[str, dict[str, float]] = {}
    experiments: list[Experiment] = []
    results: list[SimulationResult] = []
    for sid, layout_id in layouts.items():
        inputs: SimInputs = build_sim_inputs(ds, layout_id, cfg, net, options)
        loads[sid] = offered_load(inputs)
        used = [scenario_seed(s, sid, cfg.common_random_numbers) for s in seeds]
        exp = Experiment(
            experiment_id=f"EXP-SIM-{sid}",
            scenario_id=sid,
            layout_id=layout_id,
            config_hash=config_hash(
                {
                    "dataset": ds.provenance.config_hash,
                    "simulation": cfg.model_dump(mode="json"),
                    "scenario": sid,
                    "layout": layout_id,
                    "options": asdict(options or SimOptions()),
                }
            ),
            seed_set=tuple(used),
            model_version=flowforge.__version__,
            created_at=ds.provenance.generated_at,
            solver_params={"engine": "simpy", "crn": cfg.common_random_numbers},
        )
        experiments.append(exp)
        for rep, seed in enumerate(used):
            out: ReplicationOutput = simulate_replication(inputs, cfg, seed)
            rows.append({"scenario_id": sid, "replication": rep, "seed": seed, **out.metrics})
            for metric, value in out.metrics.items():
                if math.isfinite(value):
                    results.append(
                        SimulationResult(
                            result_id=f"{sid}-R{rep:03d}-{metric}"[:64],
                            experiment_id=exp.experiment_id,
                            replication_id=rep,
                            seed=seed,
                            metric=metric,
                            value=value,
                            unit=_unit(metric),
                        )
                    )
    reps = pd.DataFrame(rows)
    metrics = [m for m in KEY_METRICS if m in reps.columns] + sorted(
        c
        for c in reps.columns
        if c.startswith(("machine_utilization_", "operator_utilization_", "queue_wait_h_mean_"))
    )
    return ExperimentOutput(
        replications=reps,
        summary=summarise(reps, metrics, cfg.confidence_level),
        paired=paired_differences(reps, metrics, reference, cfg.confidence_level),
        offered_load=loads,
        experiments=tuple(experiments),
        results=tuple(results),
        reference=reference,
    )


def _unit(metric: str) -> str:
    if "_h_mean" in metric:
        return "h"
    if "utilization" in metric or "share" in metric:
        return "fraction"
    if metric.endswith("units_per_day"):
        return "units/day"
    if metric.endswith("_m_per_day"):
        return "m/day"
    if metric == "handling_cost_per_day":
        return "currency/day"
    if "batches" in metric:
        return "batches"
    if metric == "wip_units_mean":
        return "units"
    return "1"


def metric_unit(metric: str) -> str:
    """Unit of a simulation metric (as stored in ``SimulationResult.unit``)."""
    return _unit(metric)
