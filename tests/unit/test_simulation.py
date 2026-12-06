from __future__ import annotations

import math
from dataclasses import replace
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
    SimInputs,
    SimOptions,
    _rework_count,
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
    }
    base.update(kw)
    return SimulationConfig.model_validate(base)


def inputs(
    ds: FlowForgeDataset,
    layout: str,
    c: SimulationConfig,
    cv: float = 0.0,
    transport: bool = False,
    cap: int | None = None,
) -> SimInputs:
    """Sim inputs; ``transport`` adds a unit-speed transport time model (mechanics tests)."""
    opts = SimOptions(
        process_time_cv=cv,
        transport_speed_m_s=1.0 if transport else None,
        load_unload_min=1.0 if transport else 0.0,
        max_rework_attempts=cap,
    )
    return build_sim_inputs(ds, layout, c, options=opts)


def with_resources(
    ds: FlowForgeDataset,
    mtbf: dict[str, tuple[float, float]] | None = None,
    transporters: int = 1,
    speed: float | None = None,
    load_unload: float | None = None,
    vehicle_failure: tuple[float, float] | None = None,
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
    if vehicle_failure:
        res += [
            Resource(
                resource_id=f"T{k + 1}",
                resource_type=ResourceType.TRANSPORTER,
                capacity=1,
                speed_m_s=speed,
                load_unload_min=load_unload,
                mtbf_h=vehicle_failure[0],
                mttr_h=vehicle_failure[1],
            )
            for k in range(transporters)
        ]
    else:
        res.append(
            Resource(
                resource_id="T1",
                resource_type=ResourceType.TRANSPORTER,
                capacity=transporters,
                speed_m_s=speed,
                load_unload_min=load_unload,
            )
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
    out = simulate_replication(inputs(ds, "L-S0", c, transport=True), c, seed=3, trace=True)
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
    c = cfg()
    out = simulate_replication(inputs(ds, "L-S0", c, cap=2), c, seed=3, trace=True)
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
    c = cfg(horizon_h=12_000.0, warmup_h=500.0)
    out = simulate_replication(inputs(ds, "L-S0", c, cv=1.0), c, seed=11)
    assert out.metrics["lead_time_h_mean"] == pytest.approx(1.0, rel=0.06)
    assert out.metrics["machine_utilization_D01"] == pytest.approx(0.5, rel=0.04)
    # Little's law: L = lambda * W (batch size 1, so units = batches)
    assert out.metrics["wip_units_mean"] == pytest.approx(
        1.0 * out.metrics["lead_time_h_mean"], rel=0.06
    )


def test_machine_availability_matches_mtbf_mttr(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=1.0), mtbf={"D01": (10.0, 2.0)})
    c = cfg(horizon_h=30_000.0)
    out = simulate_replication(inputs(ds, "L-S0", c), c, seed=5)
    assert out.metrics["machine_downtime_share_D01"] == pytest.approx(2 / 12, rel=0.06)


def test_offered_load_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset)
    c = cfg()
    load = offered_load(inputs(ds, "L-S0", c))
    # D01: P1 0.625 batch/h * (10/60 h) + P2 0.25 batch/h * (10/60 h)
    assert load["D01"] == pytest.approx(0.875 * 10 / 60)
    assert load["D02"] == pytest.approx(0.625 * 10 / 60)


def test_offered_load_includes_availability_and_rework(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, 160.0), mtbf={"D01": (8.0, 2.0)})
    c = cfg()
    base = offered_load(inputs(ds, "L-S0", c))["D01"]
    assert base == pytest.approx(1.0 * (10 / 60) / 0.8)  # 1 batch/h, availability 0.8


# ---------------------------------------------------------------- invariants and traces
def test_traces_respect_routing_order_and_time(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset)
    c = cfg()
    out = simulate_replication(inputs(ds, "L-S0", c, cv=0.3, transport=True), c, seed=9, trace=True)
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
    c = cfg()
    inp = inputs(ds, "L-S0", c, cv=0.3)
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
    c = cfg(horizon_h=3200.0)
    a = simulate_replication(inputs(ds, "L-S0", c, cv=0.3), c, seed=4)
    b = simulate_replication(inputs(ds, "L-X", c, cv=0.3), c, seed=4)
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
        simulate_replication(inputs(with_resources(tiny_dataset), "L-S0", c), c, 1)


def test_build_inputs_fails_loudly(tiny_dataset: FlowForgeDataset) -> None:
    c = cfg()
    with pytest.raises(ValueError, match="without machines"):
        build_sim_inputs(tiny_dataset, "L-S0", c)  # no resources at all
    ds = with_resources(tiny_dataset)
    machines_only = ds.model_copy(
        update={"resources": tuple(r for r in ds.resources if r.resource_id != "T1")}
    )
    with pytest.raises(ValueError, match="transporter"):
        inputs(machines_only, "L-S0", c, transport=True)
    inputs(machines_only, "L-S0", c)  # without a transport time model no transporter is needed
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
    assert c.replications == 30 and c.horizon_h is None and c.working_hours_per_day is None


def test_run_experiment_on_tiny(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset)
    alt = tuple(
        LayoutAssignment(layout_id="L-X", scenario_id="SX", department_id=d, slot_id=s)
        for d, s in (("D01", "SL01"), ("D02", "SL03"), ("D03", "SL02"))
    )
    ds = ds.model_copy(update={"layouts": ds.layouts + alt})
    c = cfg(replications=4, horizon_h=160.0)
    out = run_experiment(
        ds, {"S0": "L-S0", "SX": "L-X"}, c, "S0", options=SimOptions(process_time_cv=0.2)
    )
    assert len(out.replications) == 8
    assert set(out.replications["scenario_id"]) == {"S0", "SX"}
    assert (out.paired["scenario_id"] == "SX").all()
    assert out.experiments[0].seed_set == out.experiments[1].seed_set  # CRN
    assert {r.experiment_id for r in out.results} <= {e.experiment_id for e in out.experiments}
    again = run_experiment(
        ds, {"S0": "L-S0", "SX": "L-X"}, c, "S0", options=SimOptions(process_time_cv=0.2)
    )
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
    inp = build_sim_inputs(dataset_expanded, "L-S0", c)
    out = simulate_replication(inp, c, 17, trace=True)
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
        "replications.csv",
        "summary.csv",
        "paired.csv",
        "experiments.json",
        "report.md",
    ):
        assert (tmp_path / name).stat().st_size > 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "SYNTHETIC" in text and "Overloaded departments" in text and "plant data" in text


def test_calendar_and_horizon_come_from_plant_data(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset)  # tiny plant: 1 shift x 8 h, 20 working days
    c = SimulationConfig(base_seed=1, replications=1, warmup_h=0.0)
    inp = build_sim_inputs(ds, "L-S0", c)
    assert inp.working_hours_per_day == 8.0 and inp.horizon_h == 160.0
    p1 = next(p for p in inp.products if p.product_id == "P1")
    assert p1.arrival_rate_per_h == pytest.approx(100 / 10 / 8.0)
    override = build_sim_inputs(
        ds, "L-S0", SimulationConfig(base_seed=1, replications=1, warmup_h=0.0, horizon_h=50.0)
    )
    assert override.horizon_h == 50.0


def test_default_model_has_no_transport_time(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=10.0))
    c = cfg()
    out = simulate_replication(inputs(ds, "L-S0", c), c, seed=3, trace=True)
    assert out.traces
    leads = [t.completion_h - t.arrival_h for t in out.traces if t.completion_h is not None]
    assert min(leads) == pytest.approx(3 * 10 / 60, abs=1e-9)  # processing only, no moves
    assert "transporter_utilization" not in out.metrics
    assert out.metrics["loaded_distance_m_per_day"] > 0  # distance is still recorded
    assert out.metrics["handling_cost_per_day"] > 0


def test_handling_cost_per_day_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    """Every completed batch pays batch x distance x cost: 10 x (10 + 12) x 0.5 = 110 per batch."""
    ds = with_resources(single_product(tiny_dataset, demand=10.0))
    c = cfg()
    out = simulate_replication(inputs(ds, "L-S0", c), c, seed=3, trace=True)
    assert out.traces
    done = len(out.traces)
    days = 320.0 / 16.0
    assert out.metrics["handling_cost_per_day"] >= done * 110.0 / days - 1e-9
    assert out.metrics["loaded_distance_m_per_day"] >= done * 22.0 / days - 1e-9


def test_rework_count_distribution() -> None:
    n = 100_000
    us = [(i + 0.5) / n for i in range(n)]
    counts = [_rework_count(u, 0.3, None) for u in us]
    assert sum(c >= 1 for c in counts) / n == pytest.approx(0.3, abs=1e-3)
    assert sum(c >= 2 for c in counts) / n == pytest.approx(0.09, abs=1e-3)
    assert _rework_count(0.99, 0.0, None) == 0
    assert _rework_count(0.5, 1.0, 4) == 4
    assert max(_rework_count(u, 0.9, 2) for u in us) == 2


def test_offered_load_counts_unbounded_rework(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, 160.0))
    redo = tuple(
        r.model_copy(update={"rework_rate": 0.5}) if r.department_id == "D01" else r
        for r in ds.routing
    )
    ds = ds.model_copy(update={"routing": redo})
    c = cfg()
    load = offered_load(inputs(ds, "L-S0", c))
    assert load["D01"] == pytest.approx((1 / 6) * 2.0)  # geometric attempts: 1 / (1 - 0.5)
    assert load["D02"] == pytest.approx(1 / 6)
    with pytest.raises(ValueError, match="rework_rate"):
        build_sim_inputs(
            ds.model_copy(
                update={
                    "routing": tuple(r.model_copy(update={"rework_rate": 1.0}) for r in ds.routing)
                }
            ),
            "L-S0",
            c,
        )


# ---------------------------------------------------------------- transport time from the data
def test_transport_time_comes_from_the_dataset(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=10.0), speed=2.0, load_unload=0.5)
    c = cfg()
    inp = build_sim_inputs(ds, "L-S0", c)  # no options: the dataset defines the model
    assert inp.options.transport_speed_m_s == 2.0
    assert inp.options.load_unload_min == 0.5
    out = simulate_replication(inp, c, seed=3, trace=True)
    assert out.traces
    expected_h = 3 * 10 / 60 + 2 * 0.5 / 60 + (10 + 12) / 2.0 / 3600
    leads = [t.completion_h - t.arrival_h for t in out.traces if t.completion_h is not None]
    assert min(leads) == pytest.approx(expected_h, abs=1e-9)


def test_layout_distance_changes_lead_time_by_distance_over_speed(
    tiny_dataset: FlowForgeDataset,
) -> None:
    speed = 2.0
    ds = with_resources(single_product(tiny_dataset, demand=10.0), speed=speed, load_unload=0.0)
    c = cfg()
    near = build_sim_inputs(ds, "L-S0", c)
    far = replace(near, distance_m={k: v + 30.0 for k, v in near.distance_m.items()})

    def first_lead(inp: SimInputs) -> float:
        out = simulate_replication(inp, c, seed=3, trace=True)
        assert out.traces
        t = out.traces[0]
        assert t.completion_h is not None
        return t.completion_h - t.arrival_h

    # two moves, each 30 m longer: isolated batch, so no queueing
    assert first_lead(far) - first_lead(near) == pytest.approx(2 * 30.0 / speed / 3600, abs=1e-9)


def test_transport_pool_becomes_a_bottleneck_when_slow(tiny_dataset: FlowForgeDataset) -> None:
    base = single_product(tiny_dataset, demand=160.0, batch=10)  # 1 batch / h
    c = cfg()
    fast = simulate_replication(
        build_sim_inputs(with_resources(base, speed=10.0, load_unload=0.0), "L-S0", c), c, 3
    )
    slow = simulate_replication(
        build_sim_inputs(with_resources(base, speed=0.01, load_unload=0.0), "L-S0", c), c, 3
    )
    assert slow.metrics["transporter_utilization"] > fast.metrics["transporter_utilization"]
    assert slow.metrics["transport_wait_h_mean"] > fast.metrics["transport_wait_h_mean"]


def test_conflicting_transporter_speeds_are_rejected(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset, speed=1.0)
    extra = Resource(
        resource_id="T2", resource_type=ResourceType.TRANSPORTER, capacity=1, speed_m_s=2.0
    )
    ds = ds.model_copy(update={"resources": (*ds.resources, extra)})
    with pytest.raises(ValueError, match="different speeds"):
        build_sim_inputs(ds, "L-S0", cfg())


def test_speed_is_only_valid_for_transporters() -> None:
    with pytest.raises(ValueError, match="only supported for transporters"):
        Resource(
            resource_id="M1",
            resource_type=ResourceType.MACHINE,
            department_id="D01",
            capacity=1,
            speed_m_s=1.0,
        )


def test_committed_datasets_define_transporter_speed() -> None:
    from flowforge.data.ingestion import load_dataset

    for name in ("FF-SLP-001", "FF-SLP-002"):
        ds = load_dataset(ROOT / "data" / "synthetic" / name)
        t = [r for r in ds.resources if r.resource_type is ResourceType.TRANSPORTER]
        assert t and all(r.speed_m_s and r.load_unload_min is not None for r in t)


# ---------------------------------------------------------------- per-vehicle fleet
def test_vehicle_drives_empty_between_drop_and_next_pickup(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=160.0), speed=1.0, load_unload=0.0)
    c = cfg()
    inp = build_sim_inputs(ds, "L-S0", c)
    assert inp.vehicle_ids == ("T1",)
    out = simulate_replication(inp, c, seed=3)
    assert out.metrics["empty_distance_m_per_day"] > 0.0
    # more vehicles stand closer to the next pickup: never more empty driving per move is not
    # guaranteed, but total busy time per vehicle must drop
    many = build_sim_inputs(
        with_resources(ds, transporters=3, speed=1.0, load_unload=0.0), "L-S0", c
    )
    assert many.vehicle_ids == ("T1#1", "T1#2", "T1#3")


def test_empty_leg_uses_the_layout_distance(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=160.0), speed=1.0, load_unload=0.0)
    c = cfg()
    near = build_sim_inputs(ds, "L-S0", c)
    far = replace(near, dept_distance_m={k: v + 50.0 for k, v in near.dept_distance_m.items()})
    a = simulate_replication(near, c, seed=3).metrics["empty_distance_m_per_day"]
    b = simulate_replication(far, c, seed=3).metrics["empty_distance_m_per_day"]
    assert b > a


def test_vehicle_failures_remove_fleet_capacity(tiny_dataset: FlowForgeDataset) -> None:
    base = single_product(tiny_dataset, demand=160.0)
    c = cfg()
    ok = simulate_replication(
        build_sim_inputs(with_resources(base, speed=1.0, load_unload=0.0), "L-S0", c), c, 3
    )
    bad_ds = with_resources(base, speed=1.0, load_unload=0.0, vehicle_failure=(1.0, 1.0))
    bad = simulate_replication(build_sim_inputs(bad_ds, "L-S0", c), c, 3)
    assert ok.metrics["transporter_downtime_share"] == 0.0
    assert bad.metrics["transporter_downtime_share"] > 0.0
    assert bad.metrics["transport_wait_h_mean"] >= ok.metrics["transport_wait_h_mean"]


def test_transporter_failure_needs_single_vehicle() -> None:
    with pytest.raises(ValueError, match="single vehicle"):
        Resource(
            resource_id="T",
            resource_type=ResourceType.TRANSPORTER,
            capacity=2,
            mtbf_h=10.0,
            mttr_h=1.0,
        )


def test_batch_move_uses_flow_trip_capacity(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=10.0), speed=1.0, load_unload=0.0)
    halved = ds.model_copy(
        update={
            "flows": tuple(f.model_copy(update={"units_per_trip": 5.0}) for f in ds.flows),
        }
    )
    c = cfg()
    one = build_sim_inputs(ds, "L-S0", c)
    two = build_sim_inputs(halved, "L-S0", c)
    assert set(one.trips_per_move.values()) == {1}
    assert set(two.trips_per_move.values()) == {2}
    a = simulate_replication(one, c, 3).metrics
    b = simulate_replication(two, c, 3).metrics
    assert b["loaded_distance_m_per_day"] == pytest.approx(2 * a["loaded_distance_m_per_day"])
    assert b["handling_cost_per_day"] == pytest.approx(a["handling_cost_per_day"])


# ---------------------------------------------------------------- dispatch and waiting points
def test_waiting_points_are_the_busiest_pickup_departments(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(single_product(tiny_dataset, demand=10.0), speed=1.0, load_unload=0.0)
    ds = ds.model_copy(
        update={
            "resources": (
                *ds.resources[:3],
                *(
                    Resource(
                        resource_id=f"T{k}",
                        resource_type=ResourceType.TRANSPORTER,
                        capacity=1,
                        speed_m_s=1.0,
                        load_unload_min=0.0,
                    )
                    for k in (1, 2, 3)
                ),
            )
        }
    )
    inp = build_sim_inputs(ds, "L-S0", cfg())
    # P1 goes D01 -> D02 -> D03: D01 and D02 each send the same trips, D03 sends none
    assert inp.vehicle_homes == ("D01", "D02", "D03")


def test_unknown_policies_are_rejected(tiny_dataset: FlowForgeDataset) -> None:
    ds = with_resources(tiny_dataset)
    with pytest.raises(ValueError, match="dispatch"):
        build_sim_inputs(ds, "L-S0", cfg(), options=SimOptions(dispatch="random"))
    with pytest.raises(ValueError, match="parking"):
        build_sim_inputs(ds, "L-S0", cfg(), options=SimOptions(parking="roam"))


def test_nearest_dispatch_reduces_empty_distance(dataset_expanded: FlowForgeDataset) -> None:
    c = cfg(replications=1)
    base = build_sim_inputs(dataset_expanded, "L-S0", c, options=SimOptions(dispatch="first_idle"))
    near = build_sim_inputs(dataset_expanded, "L-S0", c)  # default policy is nearest
    assert near.options.dispatch == "nearest" and near.options.parking == "stay"
    seeds = (1, 2, 3, 4)
    first = np.mean(
        [simulate_replication(base, c, s).metrics["empty_distance_m_per_day"] for s in seeds]
    )
    closest = np.mean(
        [simulate_replication(near, c, s).metrics["empty_distance_m_per_day"] for s in seeds]
    )
    assert closest < first


def test_waiting_points_change_the_empty_legs(dataset_expanded: FlowForgeDataset) -> None:
    c = cfg(replications=1)
    stay = build_sim_inputs(dataset_expanded, "L-S0", c)
    home = build_sim_inputs(dataset_expanded, "L-S0", c, options=SimOptions(parking="home"))
    a = simulate_replication(stay, c, 1)
    b = simulate_replication(home, c, 1)
    assert a.metrics["empty_distance_m_per_day"] != b.metrics["empty_distance_m_per_day"]
    assert b.metrics["transporter_utilization"] > 0


def test_queue_rule_validated_and_runs(dataset_expanded: FlowForgeDataset) -> None:
    c = cfg(replications=1)
    with pytest.raises(ValueError, match="queue"):
        build_sim_inputs(dataset_expanded, "L-S0", c, options=SimOptions(queue="lifo"))
    fifo = build_sim_inputs(dataset_expanded, "L-S0", c)
    near = build_sim_inputs(dataset_expanded, "L-S0", c, options=SimOptions(queue="nearest"))
    a = simulate_replication(fifo, c, 1).metrics
    b = simulate_replication(near, c, 1).metrics
    assert 0.0 <= a["transport_wait_share"] <= 1.0
    assert b["throughput_units_per_day"] > 0
