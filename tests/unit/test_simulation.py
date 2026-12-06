from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from flowforge.core.config import SimulationConfig, load_simulation_config
from flowforge.core.schemas import (
    FlowForgeDataset,
    LayoutAssignment,
    Product,
    Resource,
    ResourceType,
    RoutingStep,
)
from flowforge.simulation.experiment import (
    _ci,
    paired_differences,
    replication_seeds,
    run_experiment,
    scenario_seed,
)
from flowforge.simulation.model import (
    build_sim_inputs,
    offered_load,
    simulate_replication,
    stream,
)

ROOT = Path(__file__).resolve().parents[2]


def cfg(**kw: object) -> SimulationConfig:
    base: dict[str, object] = {
        "base_seed": 1,
        "replications": 5,
        "warmup_h": 0.0,
        "horizon_h": 320.0,
        "working_hours_per_day": 16.0,
        "process_time_cv": 0.0,
        "transporter_speed_m_s": 1.0,
        "load_unload_min": 1.0,
        "empty_return_factor": 1.0,
        "max_rework_attempts": 3,
    }
    base.update(kw)
    return SimulationConfig.model_validate(base)


def with_resources(
    ds: FlowForgeDataset,
    mtbf: dict[str, tuple[float, float]] | None = None,
    transporters: int = 1,
) -> FlowForgeDataset:
    res: list[Resource] = []
    for i, d in enumerate(("D01", "D02", "D03"), start=1):
        f = (mtbf or {}).get(d)
        res.append(
            Resource(
                resource_id=f"M{i}",
                resource_type=ResourceType.MACHINE,
                department_id=d,
                capacity=1,
                mtbf_h=f[0] if f else None,
                mttr_h=f[1] if f else None,
            )
        )
    res.append(
        Resource(resource_id="T1", resource_type=ResourceType.TRANSPORTER, capacity=transporters)
    )
    return ds.model_copy(update={"resources": tuple(res)})


def single_product(ds: FlowForgeDataset, demand: float, batch: int = 10) -> FlowForgeDataset:
    """Keep only P1 (D01 -> D02 -> D03) with the given demand."""
    p = Product(
        product_id="P1", name="p1", family="F1", demand_per_day=demand, batch_size_units=batch
    )
    routing = tuple(r for r in ds.routing if r.product_id == "P1")
    flows = tuple(f for f in ds.flows if f.product_id == "P1")
    return ds.model_copy(update={"products": (p,), "routing": routing, "flows": flows})


# ---------------------------------------------------------------- deterministic reference cases
def test_isolated_batch_lead_time_is_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=10.0))  # 1 batch / 16 h
    c = cfg()
    out = simulate_replication(build_sim_inputs(ds, "L-S0", c), c, seed=3, trace=True)
    assert out.traces
    # 3 steps x 10 units x 1 min; routed 10 m (D01-D02) + 12 m (D02-D03) at 1 m/s; 2 moves x 1 min
    expected_h = 3 * 10 / 60 + 2 * 1 / 60 + (10 + 12) / 3600
    leads = [t.completion_h - t.arrival_h for t in out.traces if t.completion_h is not None]
    assert min(leads) == pytest.approx(expected_h, abs=1e-9)
    assert all(x >= expected_h - 1e-9 for x in leads)


def test_rework_repeats_process_time(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=10.0))
    redo = tuple(
        r.model_copy(update={"rework_rate": 1.0}) if r.department_id == "D02" else r
        for r in ds.routing
    )
    ds = ds.model_copy(update={"routing": redo})
    c = cfg(max_rework_attempts=2)
    out = simulate_replication(build_sim_inputs(ds, "L-S0", c), c, seed=3, trace=True)
    assert out.traces
    t = out.traces[0]
    by_dept = {d: e - s for d, s, e in t.steps}
    assert by_dept["D01"] == pytest.approx(10 / 60)
    assert by_dept["D02"] == pytest.approx(3 * 10 / 60)  # 1 + 2 rework attempts (capped)


def test_mm1_queue_matches_theory(tiny_dataset: FlowForgeDataset) -> None:
    """One machine, one step, exponential service: mean sojourn W = 1 / (mu - lambda)."""
    ds = with_resources(single_product(tiny_dataset, demand=16.0, batch=1))  # lambda = 1 / h
    one = tuple(r for r in ds.routing if r.department_id == "D01")
    one = tuple(
        r.model_copy(update={"process_time_min_per_unit": 30.0}) for r in one
    )  # mean service 0.5 h, mu = 2
    ds = ds.model_copy(update={"routing": one, "flows": ()})
    c = cfg(process_time_cv=1.0, horizon_h=12_000.0, warmup_h=500.0)
    out = simulate_replication(build_sim_inputs(ds, "L-S0", c), c, seed=11)
    assert out.metrics["lead_time_h_mean"] == pytest.approx(1.0, rel=0.06)
    assert out.metrics["machine_utilization_D01"] == pytest.approx(0.5, rel=0.04)
    # Little's law: L = lambda * W (batch size 1, so units = batches)
    assert out.metrics["wip_units_mean"] == pytest.approx(
        1.0 * out.metrics["lead_time_h_mean"], rel=0.06
    )


def test_machine_availability_matches_mtbf_mttr(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=1.0), mtbf={"D01": (10.0, 2.0)})
    c = cfg(horizon_h=30_000.0)
    out = simulate_replication(build_sim_inputs(ds, "L-S0", c), c, seed=5)
    assert out.metrics["machine_downtime_share_D01"] == pytest.approx(2 / 12, rel=0.06)


def test_offered_load_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset)
    c = cfg()
    load = offered_load(build_sim_inputs(ds, "L-S0", c), c)
    # D01: P1 0.625 batch/h * (10/60 h) + P2 0.25 batch/h * (10/60 h)
    assert load["D01"] == pytest.approx(0.875 * 10 / 60)
    assert load["D02"] == pytest.approx(0.625 * 10 / 60)


def test_offered_load_includes_availability_and_rework(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, 160.0), mtbf={"D01": (8.0, 2.0)})
    c = cfg()
    base = offered_load(build_sim_inputs(ds, "L-S0", c), c)["D01"]
    assert base == pytest.approx(1.0 * (10 / 60) / 0.8)  # 1 batch/h, availability 0.8


# ---------------------------------------------------------------- invariants and traces
def test_traces_respect_routing_order_and_time(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset)
    c = cfg(process_time_cv=0.3)
    out = simulate_replication(build_sim_inputs(ds, "L-S0", c), c, seed=9, trace=True)
    assert out.traces
    seq = {
        p.product_id: [
            r.department_id
            for r in sorted(
                (r for r in ds.routing if r.product_id == p.product_id),
                key=lambda r: r.operation_sequence,
            )
        ]
        for p in ds.products
    }
    for t in out.traces:
        assert [s[0] for s in t.steps] == seq[t.product_id]
        assert t.arrival_h <= t.steps[0][1]
        for (_, s, e), (_, s2, _) in zip(t.steps, t.steps[1:], strict=False):
            assert s < e <= s2
        assert t.completion_h is not None and t.completion_h >= t.steps[-1][2]
    assert out.arrived_batches == out.completed_batches + out.in_system_end
    for name, used in out.max_in_use.items():
        assert used <= out.capacities[name]


def test_determinism_and_seed_sensitivity(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset, mtbf={"D02": (20.0, 1.0)})
    c = cfg(process_time_cv=0.3)
    inp = build_sim_inputs(ds, "L-S0", c)
    a = simulate_replication(inp, c, seed=21).metrics
    b = simulate_replication(inp, c, seed=21).metrics
    d = simulate_replication(inp, c, seed=22).metrics
    assert a == b
    assert a["lead_time_h_mean"] != d["lead_time_h_mean"]


def test_common_random_numbers_share_demand_across_layouts(
    tiny_dataset: FlowForgeDataset,
) -> None:
    ds = with_resources(tiny_dataset)
    alt = tuple(
        LayoutAssignment(layout_id="L-X", scenario_id="SX", department_id=d, slot_id=s)
        for d, s in (("D01", "SL01"), ("D02", "SL03"), ("D03", "SL02"))
    )
    ds = ds.model_copy(update={"layouts": ds.layouts + alt})
    c = cfg(process_time_cv=0.3, horizon_h=3200.0)
    a = simulate_replication(build_sim_inputs(ds, "L-S0", c), c, seed=4)
    b = simulate_replication(build_sim_inputs(ds, "L-X", c), c, seed=4)
    assert a.arrived_batches == b.arrived_batches  # same demand under both layouts
    # per batch loaded metres: L-S0 22 (P1) / 2 (P2); L-X 14 (P1) / 10 (P2)
    assert a.metrics["loaded_distance_m_per_day"] != b.metrics["loaded_distance_m_per_day"]
    assert b.metrics["loaded_distance_m_per_day"] < a.metrics["loaded_distance_m_per_day"]


def test_stream_is_named_and_stable() -> None:
    assert stream(1, "a").random() == stream(1, "a").random()
    assert stream(1, "a").random() != stream(1, "b").random()
    assert stream(1, "a").random() != stream(2, "a").random()


def test_warmup_must_be_below_horizon(tiny_dataset: FlowForgeDataset) -> None:
    c = cfg(warmup_h=400.0)
    with pytest.raises(ValueError, match="warmup"):
        simulate_replication(build_sim_inputs(with_resources(tiny_dataset), "L-S0", c), c, 1)


def test_build_inputs_fails_loudly(tiny_dataset: FlowForgeDataset) -> None:
    c = cfg()
    with pytest.raises(ValueError, match="transporter"):
        build_sim_inputs(tiny_dataset, "L-S0", c)  # no resources at all
    ds = with_resources(tiny_dataset)
    broken = ds.model_copy(update={"flows": ds.flows[:1]})
    with pytest.raises(ValueError, match="no flow record"):
        build_sim_inputs(broken, "L-S0", c)
    extra = RoutingStep(
        routing_id="X",
        product_id="P1",
        operation_sequence=9,
        department_id="D09",
        process_time_min_per_unit=1.0,
        setup_time_min_per_batch=0.0,
    )
    gone = ds.model_copy(update={"routing": (*ds.routing, extra)})
    with pytest.raises(ValueError, match="without machines"):
        build_sim_inputs(gone, "L-S0", c)


# ---------------------------------------------------------------- statistics
def test_confidence_interval_hand_calculated() -> None:
    mean, sd, lo, hi, n = _ci(pd.Series([1.0, 2.0, 3.0, 4.0, 5.0]), 0.95)
    half = float(stats.t.ppf(0.975, 4)) * math.sqrt(2.5) / math.sqrt(5)
    assert (mean, n) == (3.0, 5)
    assert sd == pytest.approx(math.sqrt(2.5))
    assert (lo, hi) == (pytest.approx(3 - half), pytest.approx(3 + half))
    assert half == pytest.approx(1.9632, abs=1e-3)


def test_ci_handles_missing_and_single_values() -> None:
    assert _ci(pd.Series([math.nan, math.nan]), 0.95)[4] == 0
    mean, sd, lo, _hi, n = _ci(pd.Series([2.0, math.nan]), 0.95)
    assert (mean, n) == (2.0, 1) and math.isnan(sd) and math.isnan(lo)


def test_paired_differences_use_replication_pairing() -> None:
    reps = pd.DataFrame(
        {
            "scenario_id": ["S0"] * 4 + ["S1"] * 4,
            "replication": [0, 1, 2, 3] * 2,
            "m": [10.0, 20.0, 30.0, 40.0, 9.0, 19.0, 29.0, 39.0],
        }
    )
    p = paired_differences(reps, ["m"], "S0", 0.95)
    row = p.iloc[0]
    assert row["mean_diff"] == -1.0 and row["sd_diff"] == 0.0  # constant paired difference
    assert row["ci_low"] == -1.0 and row["ci_high"] == -1.0
    assert bool(row["ci_excludes_zero"])


def test_seeds_are_unique_reproducible_and_crn_aware() -> None:
    s = replication_seeds(7, 30)
    assert s == replication_seeds(7, 30) and len(set(s)) == 30
    assert scenario_seed(s[0], "S1", True) == s[0]
    assert scenario_seed(s[0], "S1", False) != scenario_seed(s[0], "S2", False)


def test_config_file_loads() -> None:
    c = load_simulation_config(ROOT / "configs" / "simulation.yaml")
    assert c.replications == 30 and c.working_hours_per_day == 16.0


def test_run_experiment_on_tiny(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset)
    alt = tuple(
        LayoutAssignment(layout_id="L-X", scenario_id="SX", department_id=d, slot_id=s)
        for d, s in (("D01", "SL01"), ("D02", "SL03"), ("D03", "SL02"))
    )
    ds = ds.model_copy(update={"layouts": ds.layouts + alt})
    c = cfg(replications=4, horizon_h=160.0, process_time_cv=0.2)
    out = run_experiment(ds, {"S0": "L-S0", "SX": "L-X"}, c, "S0")
    assert len(out.replications) == 8
    assert set(out.replications["scenario_id"]) == {"S0", "SX"}
    assert (out.paired["scenario_id"] == "SX").all()
    assert out.experiments[0].seed_set == out.experiments[1].seed_set  # CRN
    assert {r.experiment_id for r in out.results} <= {e.experiment_id for e in out.experiments}
    again = run_experiment(ds, {"S0": "L-S0", "SX": "L-X"}, c, "S0")
    pd.testing.assert_frame_equal(out.replications, again.replications)
    with pytest.raises(ValueError, match="reference"):
        run_experiment(ds, {"S0": "L-S0"}, c, "S9")
    no_crn = run_experiment(
        ds,
        {"S0": "L-S0", "SX": "L-X"},
        cfg(replications=4, horizon_h=160.0, common_random_numbers=False),
        "S0",
    )
    assert no_crn.experiments[0].seed_set != no_crn.experiments[1].seed_set


def test_dataset_scale_run_conserves_entities(dataset_expanded: FlowForgeDataset) -> None:
    c = load_simulation_config(ROOT / "configs" / "simulation.yaml")
    out = simulate_replication(build_sim_inputs(dataset_expanded, "L-S0", c), c, 17, trace=True)
    assert out.arrived_batches == out.completed_batches + out.in_system_end
    assert out.traces is not None and len(out.traces) == out.completed_batches
    assert np.isfinite(out.metrics["throughput_units_per_day"])


def test_run_simulation_script(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "run_simulation", ROOT / "scripts" / "run_simulation.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path), "--replications", "2"]) == 0
    for name in (
        "replications_base.csv",
        "summary_base.csv",
        "paired_three_shift.csv",
        "experiments.json",
        "report.md",
    ):
        assert (tmp_path / name).stat().st_size > 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "SYNTHETIC" in text and "Overloaded departments" in text
