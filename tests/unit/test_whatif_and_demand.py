from __future__ import annotations

from pathlib import Path

import pytest

from flowforge.core.config import (
    SimulationConfig,
    SlpConfig,
    load_optimization_config,
)
from flowforge.core.schemas import FlowForgeDataset, Product, Resource, ResourceType
from flowforge.data.ingestion import validate_all
from flowforge.optimization.demand_sensitivity import demand_sensitivity, scale_demand
from flowforge.optimization.scenario_manager import run_scenarios
from flowforge.simulation.model import build_sim_inputs, offered_load, simulate_replication
from flowforge.simulation.whatif import WHATIF_PREFIX, add_machines, required_extra_machines

ROOT = Path(__file__).resolve().parents[2]


def cfg(**kw: object) -> SimulationConfig:
    base: dict[str, object] = {
        "base_seed": 1,
        "replications": 3,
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


def tiny_with_resources(
    ds: FlowForgeDataset, mtbf: dict[str, tuple[float, float]] | None = None
) -> FlowForgeDataset:
    """P1 only (1 batch/h at 16 h/day: 160 units/day, batch 10), one machine per department."""
    p = Product(product_id="P1", name="p1", family="F1", demand_per_day=160.0, batch_size_units=10)
    res = [
        Resource(
            resource_id=f"M{i}",
            resource_type=ResourceType.MACHINE,
            department_id=d,
            capacity=1,
            mtbf_h=(mtbf or {}).get(d, (None, None))[0],
            mttr_h=(mtbf or {}).get(d, (None, None))[1],
        )
        for i, d in enumerate(("D01", "D02", "D03"), start=1)
    ]
    res.append(Resource(resource_id="T1", resource_type=ResourceType.TRANSPORTER, capacity=1))
    return ds.model_copy(
        update={
            "products": (p,),
            "routing": tuple(r for r in ds.routing if r.product_id == "P1"),
            "flows": tuple(f for f in ds.flows if f.product_id == "P1"),
            "resources": tuple(res),
        }
    )


# ---------------------------------------------------------------- what-if capacity
def test_add_machines_copies_and_halves_load(tiny_dataset: FlowForgeDataset) -> None:
    ds = tiny_with_resources(tiny_dataset, mtbf={"D01": (8.0, 2.0)})
    c = cfg()
    before = offered_load(build_sim_inputs(ds, "L-S0", c), c)["D01"]
    more = add_machines(ds, {"D01": 1})
    added = [r for r in more.resources if r.resource_id.startswith(WHATIF_PREFIX)]
    assert [(r.department_id, r.mtbf_h, r.mttr_h) for r in added] == [("D01", 8.0, 2.0)]
    assert len(ds.resources) == 4  # original untouched
    after = offered_load(build_sim_inputs(more, "L-S0", c), c)["D01"]
    # work 1/6 per h; capacity 1 -> 2 machines, each available 80%
    assert before == pytest.approx((1 / 6) / 0.8)
    assert after == pytest.approx((1 / 6) / 1.6)


def test_add_machines_errors(tiny_dataset: FlowForgeDataset) -> None:
    ds = tiny_with_resources(tiny_dataset)
    with pytest.raises(ValueError, match="non-negative"):
        add_machines(ds, {"D01": -1})
    with pytest.raises(ValueError, match="no machine"):
        add_machines(ds, {"D99": 1})
    assert add_machines(ds, {"D01": 0}).resources == ds.resources


def test_required_extra_machines_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    ds = tiny_with_resources(tiny_dataset)
    c = cfg()
    inp = build_sim_inputs(ds, "L-S0", c)  # every department: load 1/6
    assert required_extra_machines(inp, c, 0.5) == {}
    assert required_extra_machines(inp, c, 0.1) == {"D01": 1, "D02": 1, "D03": 1}  # 2 -> 0.083
    assert required_extra_machines(inp, c, 0.05) == {"D01": 3, "D02": 3, "D03": 3}  # 4 -> 0.0417
    with pytest.raises(ValueError, match="target"):
        required_extra_machines(inp, c, 1.0)


def test_required_machines_meet_target_with_failures(tiny_dataset: FlowForgeDataset) -> None:
    ds = tiny_with_resources(tiny_dataset, mtbf={"D01": (8.0, 2.0), "D02": (4.0, 4.0)})
    c = cfg()
    extra = required_extra_machines(build_sim_inputs(ds, "L-S0", c), c, 0.1)
    fixed = add_machines(ds, extra)
    load = offered_load(build_sim_inputs(fixed, "L-S0", c), c)
    assert all(v <= 0.1 + 1e-9 for v in load.values())
    # one machine fewer in any changed department must miss the target (minimality)
    for d, n in extra.items():
        fewer = offered_load(build_sim_inputs(add_machines(ds, {**extra, d: n - 1}), "L-S0", c), c)
        assert fewer[d] > 0.1


def test_extra_capacity_cuts_waiting_in_simulation(tiny_dataset: FlowForgeDataset) -> None:
    ds = tiny_with_resources(tiny_dataset)
    p = ds.products[0].model_copy(update={"demand_per_day": 144.0})  # rho = 0.15 / 16 h-day
    ds = ds.model_copy(update={"products": (p,)})
    slow = tuple(r.model_copy(update={"process_time_min_per_unit": 5.0}) for r in ds.routing)
    ds = ds.model_copy(update={"routing": slow})  # 50 min per batch, 0.9 batch/h -> rho 0.75
    c = cfg(process_time_cv=1.0, horizon_h=4000.0)
    one = simulate_replication(build_sim_inputs(ds, "L-S0", c), c, 3).metrics
    two = simulate_replication(
        build_sim_inputs(add_machines(ds, {"D01": 1, "D02": 1, "D03": 1}), "L-S0", c), c, 3
    ).metrics
    assert two["queue_wait_h_mean_D01"] < 0.25 * one["queue_wait_h_mean_D01"]
    assert two["queue_time_h_mean"] < one["queue_time_h_mean"]


def test_mm1_per_department_queue_wait(tiny_dataset: FlowForgeDataset) -> None:
    """M/M/1: waiting time in queue Wq = W - service = 1.0 - 0.5 = 0.5 h."""
    ds = tiny_with_resources(tiny_dataset)
    p = ds.products[0].model_copy(update={"demand_per_day": 16.0, "batch_size_units": 1})
    one = tuple(
        r.model_copy(update={"process_time_min_per_unit": 30.0})
        for r in ds.routing
        if r.department_id == "D01"
    )
    ds = ds.model_copy(update={"products": (p,), "routing": one, "flows": ()})
    c = cfg(process_time_cv=1.0, horizon_h=12_000.0, warmup_h=500.0)
    m = simulate_replication(build_sim_inputs(ds, "L-S0", c), c, 11).metrics
    assert m["queue_wait_h_mean_D01"] == pytest.approx(0.5, rel=0.1)


# ---------------------------------------------------------------- S4 demand sensitivity
def test_scale_demand(dataset_expanded: FlowForgeDataset) -> None:
    same = scale_demand(dataset_expanded, 1.0)
    assert same.products == dataset_expanded.products
    twice = scale_demand(dataset_expanded, 2.0)
    assert [p.demand_per_day for p in twice.products] == pytest.approx(
        [2 * p.demand_per_day for p in dataset_expanded.products]
    )
    assert sum(f.units_per_day for f in twice.flows) == pytest.approx(
        2 * sum(f.units_per_day for f in dataset_expanded.flows)
    )
    assert not validate_all(twice).errors
    assert twice.departments == dataset_expanded.departments  # geometry untouched
    with pytest.raises(ValueError, match="positive"):
        scale_demand(dataset_expanded, 0.0)


def test_demand_sensitivity_pins_and_regret(
    dataset_expanded: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    opt = load_optimization_config(ROOT / "configs" / "optimization.yaml")
    sset = run_scenarios(dataset_expanded, opt, slp_config, verify=False)
    nominal = sset.get("S2").assignment
    rows = demand_sensitivity(dataset_expanded, opt, slp_config, (0.5, 1.0, 2.0), nominal)
    by = {r.factor: r for r in rows}
    assert by[1.0].reopt_z == pytest.approx(1.2288, abs=5e-4)
    assert by[1.0].reopt_relocated == ("D05", "D08", "D09")
    assert by[1.0].nominal_s2_regret == pytest.approx(0.0, abs=1e-6)
    assert all(r.nominal_s2_regret >= -1e-6 for r in rows)
    assert all(r.reopt_status == "OPTIMAL" for r in rows)
    # handling cost per day is linear in demand for a fixed layout
    assert by[2.0].baseline_handling_cost_per_day == pytest.approx(
        2 * by[1.0].baseline_handling_cost_per_day
    )
    assert by[0.5].baseline_handling_cost_per_day == pytest.approx(
        0.5 * by[1.0].baseline_handling_cost_per_day
    )


def test_run_bottleneck_s4_script(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "run_bottleneck_s4", ROOT / "scripts" / "run_bottleneck_s4.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path), "--replications", "2", "--factors", "0.6", "1.0"]) == 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "HYPOTHETICAL" in text and "S4 demand sensitivity" in text
    for name in (
        "bottleneck_identification.csv",
        "s4_optimization.csv",
        "s4_simulation_summary.csv",
    ):
        assert (tmp_path / name).stat().st_size > 0
