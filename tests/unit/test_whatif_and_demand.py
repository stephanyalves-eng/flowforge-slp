from __future__ import annotations

import itertools
from pathlib import Path

import pytest

from flowforge.core.config import (
    FamilySpec,
    SimulationConfig,
    load_optimization_config,
    load_plant_config,
)
from flowforge.core.schemas import FlowForgeDataset, Product, Resource, ResourceType
from flowforge.data.ingestion import validate_all
from flowforge.optimization.demand_sensitivity import (
    demand_scenarios,
    demand_sensitivity,
    set_demand,
)
from flowforge.optimization.scenario_manager import run_scenarios
from flowforge.simulation.model import (
    SimOptions,
    build_sim_inputs,
    offered_load,
    simulate_replication,
)
from flowforge.simulation.whatif import WHATIF_PREFIX, add_machines, capacity_ladder

ROOT = Path(__file__).resolve().parents[2]


def cfg(**kw: object) -> SimulationConfig:
    base: dict[str, object] = {
        "base_seed": 1,
        "replications": 3,
        "warmup_h": 0.0,
        "horizon_h": 320.0,
        "working_hours_per_day": 16.0,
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
    before = offered_load(build_sim_inputs(ds, "L-S0", c))["D01"]
    more = add_machines(ds, {"D01": 1})
    added = [r for r in more.resources if r.resource_id.startswith(WHATIF_PREFIX)]
    assert [(r.department_id, r.mtbf_h, r.mttr_h) for r in added] == [("D01", 8.0, 2.0)]
    assert len(ds.resources) == 4  # original untouched
    after = offered_load(build_sim_inputs(more, "L-S0", c))["D01"]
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


def test_capacity_ladder_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    """Make D02 the slow department: work 1.5 machine-equivalents/h at D02, 1/6 elsewhere."""
    ds = tiny_with_resources(tiny_dataset)
    slow = tuple(
        r.model_copy(update={"process_time_min_per_unit": 9.0}) if r.department_id == "D02" else r
        for r in ds.routing
    )
    ds = ds.model_copy(update={"routing": slow})  # D02: 1 batch/h x 90 min = 1.5 h of work per h
    steps = capacity_ladder(ds, "L-S0", cfg())
    assert [s.step for s in steps] == [0, 1]
    assert steps[0].offered_load["D02"] == pytest.approx(1.5)
    assert steps[0].added_department is None and not steps[0].stable
    assert steps[1].added_department == "D02" and steps[1].extra_machines == {"D02": 1}
    assert steps[1].offered_load["D02"] == pytest.approx(0.75)  # 1.5 / 2 machines
    assert steps[1].stable and steps[1].max_load < 1.0


def test_capacity_ladder_stops_immediately_when_stable(tiny_dataset: FlowForgeDataset) -> None:
    steps = capacity_ladder(tiny_with_resources(tiny_dataset), "L-S0", cfg())
    assert len(steps) == 1 and steps[0].stable and steps[0].extra_machines == {}


def test_capacity_ladder_accounts_for_failures_and_ties(tiny_dataset: FlowForgeDataset) -> None:
    ds = tiny_with_resources(tiny_dataset, mtbf={"D01": (1.0, 1.0)})  # D01 available 50%
    steps = capacity_ladder(ds, "L-S0", cfg())
    assert steps[0].offered_load["D01"] == pytest.approx((1 / 6) / 0.5)
    assert steps[-1].stable
    # the ladder never adds to a department whose load is below the maximum at that step
    for prev, nxt in itertools.pairwise(steps):
        assert prev.offered_load[nxt.added_department or ""] == prev.max_load


def test_extra_capacity_cuts_waiting_in_simulation(tiny_dataset: FlowForgeDataset) -> None:
    ds = tiny_with_resources(tiny_dataset)
    p = ds.products[0].model_copy(update={"demand_per_day": 144.0})
    slow = tuple(r.model_copy(update={"process_time_min_per_unit": 5.0}) for r in ds.routing)
    ds = ds.model_copy(update={"products": (p,), "routing": slow})  # 0.9 batch/h x 50 min: rho 0.75
    c = cfg(horizon_h=4000.0)
    opts = SimOptions(process_time_cv=1.0)
    one = simulate_replication(build_sim_inputs(ds, "L-S0", c, options=opts), c, 3).metrics
    more = add_machines(ds, {"D01": 1, "D02": 1, "D03": 1})
    two = simulate_replication(build_sim_inputs(more, "L-S0", c, options=opts), c, 3).metrics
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
    c = cfg(horizon_h=12_000.0, warmup_h=500.0)
    inp = build_sim_inputs(ds, "L-S0", c, options=SimOptions(process_time_cv=1.0))
    waits = [
        simulate_replication(inp, c, seed).metrics["queue_wait_h_mean_D01"] for seed in range(8)
    ]
    assert sum(waits) / len(waits) == pytest.approx(0.5, rel=0.05)  # mean over 8 seeds (SE ~ 2%)


# ---------------------------------------------------------------- S4 demand sensitivity
def test_set_demand_scales_flows_with_product(dataset_expanded: FlowForgeDataset) -> None:
    p1 = next(p for p in dataset_expanded.products if p.product_id == "P01")
    new = set_demand(dataset_expanded, {"P01": p1.demand_per_day * 2})
    assert next(p for p in new.products if p.product_id == "P01").demand_per_day == pytest.approx(
        2 * p1.demand_per_day
    )
    old_units = sum(f.units_per_day for f in dataset_expanded.flows if f.product_id == "P01")
    assert sum(f.units_per_day for f in new.flows if f.product_id == "P01") == pytest.approx(
        2 * old_units
    )
    others = [f for f in new.flows if f.product_id != "P01"]
    assert others == [f for f in dataset_expanded.flows if f.product_id != "P01"]
    assert not validate_all(new).errors
    assert new.departments == dataset_expanded.departments  # geometry untouched
    with pytest.raises(ValueError, match="unknown"):
        set_demand(dataset_expanded, {"PXX": 1.0})
    with pytest.raises(ValueError, match="positive"):
        set_demand(dataset_expanded, {"P01": 0.0})


def test_demand_scenarios_use_declared_ranges(dataset_expanded: FlowForgeDataset) -> None:
    plant = load_plant_config(ROOT / "configs" / "plant_ff-slp-002.yaml")
    sc = demand_scenarios(dataset_expanded, plant.families)
    assert set(sc) == {
        "ALL_LOW", "ALL_HIGH", "FAM-HOUSING_LOW", "FAM-HOUSING_HIGH",
        "FAM-SENSOR_LOW", "FAM-SENSOR_HIGH", "FAM-CONTROL_LOW", "FAM-CONTROL_HIGH",
    }  # fmt: skip
    fam: dict[str, FamilySpec] = {f.family_id: f for f in plant.families}
    prod_family = {p.product_id: p.family for p in dataset_expanded.products}
    for sid, demand in sc.items():
        for pid, value in demand.items():
            lo, hi = fam[prod_family[pid]].demand_per_day_range
            assert value in (lo, hi)
            if sid.endswith("_LOW") and not sid.startswith("ALL"):
                assert value == lo
    assert set(sc["ALL_LOW"]) == set(prod_family)
    assert set(sc["FAM-SENSOR_HIGH"]) == {p for p, f in prod_family.items() if f == "FAM-SENSOR"}


def test_demand_sensitivity_pins_and_regret(dataset_expanded: FlowForgeDataset) -> None:
    opt = load_optimization_config(ROOT / "configs" / "optimization.yaml")
    s2 = run_scenarios(dataset_expanded, opt, verify=False).get("S2")
    plant = load_plant_config(ROOT / "configs" / "plant_ff-slp-002.yaml")
    sc = demand_scenarios(dataset_expanded, plant.families)
    subset = {k: sc[k] for k in ("ALL_LOW", "ALL_HIGH", "FAM-SENSOR_HIGH")}
    rows = demand_sensitivity(dataset_expanded, opt, subset, s2.assignment)
    assert [r.scenario_id for r in rows] == list(subset)
    for r in rows:
        assert r.reopt_status == "OPTIMAL"
        assert r.nominal_s2_regret_per_day >= -1e-6
        assert r.reopt_handling_cost_per_day <= r.baseline_handling_cost_per_day + 1e-9
    nominal = demand_sensitivity(
        dataset_expanded,
        opt,
        {"NOMINAL": {p.product_id: p.demand_per_day for p in dataset_expanded.products}},
        s2.assignment,
    )[0]
    assert nominal.reopt_assignment == s2.assignment
    assert nominal.nominal_s2_regret_per_day == pytest.approx(0.0, abs=1e-6)
    assert nominal.reopt_handling_cost_per_day == pytest.approx(368.09, abs=0.01)


def test_run_bottleneck_s4_script(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "run_bottleneck_s4", ROOT / "scripts" / "run_bottleneck_s4.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path), "--replications", "2"]) == 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "HYPOTHETICAL" in text and "S4 demand sensitivity" in text
    for name in (
        "bottleneck_identification.csv",
        "ladder_summary.csv",
        "s4_optimization.csv",
        "s4_simulation_summary.csv",
    ):
        assert (tmp_path / name).stat().st_size > 0


# ------------------------------------------------------- cost sensitivity, vehicle distance
def test_set_unit_cost_changes_only_listed_products(tiny_dataset: FlowForgeDataset) -> None:
    from flowforge.optimization.cost_sensitivity import set_unit_cost

    pid = tiny_dataset.products[0].product_id
    out = set_unit_cost(tiny_dataset, {pid: 0.5})
    for before, after in zip(tiny_dataset.flows, out.flows, strict=True):
        if before.product_id == pid:
            assert after.handling_cost_per_unit_m == 0.5
        else:
            assert after == before
    with pytest.raises(ValueError):
        set_unit_cost(tiny_dataset, {"NOPE": 1.0})
    with pytest.raises(ValueError):
        set_unit_cost(tiny_dataset, {pid: 0.0})


def test_cost_scenarios_use_declared_ranges_and_regret_is_nonnegative(
    dataset_expanded: FlowForgeDataset,
) -> None:
    from flowforge.core.config import load_optimization_config, load_plant_config
    from flowforge.optimization.cost_sensitivity import cost_scenarios, cost_sensitivity
    from flowforge.optimization.scenario_manager import run_scenarios

    root = Path(__file__).resolve().parents[2]
    plant = load_plant_config(root / "configs" / "plant_ff-slp-002.yaml")
    opt = load_optimization_config(root / "configs" / "optimization.yaml")
    scen = cost_scenarios(dataset_expanded, plant.families)
    rng = {f.family_id: f.handling_cost_per_unit_m_range for f in plant.families}
    for p in dataset_expanded.products:
        assert scen["ALL_LOW"][p.product_id] == rng[p.family][0]
        assert scen["ALL_HIGH"][p.product_id] == rng[p.family][1]
    sset = run_scenarios(dataset_expanded, opt, verify=False)
    s2 = sset.get("S2").assignment
    one = {k: scen[k] for k in ("ALL_LOW", sorted(scen)[2])}
    rows = cost_sensitivity(dataset_expanded, opt, one, {"S2": s2})
    for r in rows:
        assert r.layout_regret_per_day["S2"] >= -1e-9
        assert r.reopt_cost_per_day <= r.baseline_cost_per_day + 1e-9


def test_vehicle_distance_weights_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    import numpy as np

    from flowforge.optimization.transport import transport_weights

    ids = tuple(
        sorted({f.from_id for f in tiny_dataset.flows} | {f.to_id for f in tiny_dataset.flows})
    )
    w = transport_weights(tiny_dataset, ids)
    trips = np.zeros((len(ids), len(ids)))
    pos = {d: i for i, d in enumerate(ids)}
    for f in tiny_dataset.flows:
        trips[pos[f.from_id], pos[f.to_id]] += f.trips_per_day
    total = trips.sum()
    assert w.trips_per_day == pytest.approx(total)
    assert np.allclose(w.loaded, trips + trips.T)
    # ordered pairs j != a carry T minus the same-department mass; the pair matrix holds both orders
    inflow, outflow = trips.sum(0), trips.sum(1)
    same = float((inflow * outflow).sum() / total)
    assert w.empty.sum() == pytest.approx(2 * (total - same))


def test_vehicle_model_total_equals_loaded_plus_empty(dataset_expanded: FlowForgeDataset) -> None:
    from flowforge.optimization.transport import build_vehicle_distance_model, vehicle_distance

    model, w = build_vehicle_distance_model(dataset_expanded, "L-S0")
    vd = vehicle_distance(model, w, model.baseline)
    assert vd.total_m_per_day == pytest.approx(vd.loaded_m_per_day + vd.empty_m_per_day)
    assert model.evaluate(model.baseline).handling_cost_per_day == pytest.approx(vd.total_m_per_day)
    assert model.evaluate(model.baseline).z_total == pytest.approx(1.0)


def test_run_transport_study_script(tmp_path: Path) -> None:
    import importlib.util

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "run_transport_study", root / "scripts" / "run_transport_study.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path), "--replications", "3"]) == 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "S5-K3" in text and "SYNTHETIC" in text
    assert (tmp_path / "vehicle_distance.csv").exists()


def test_run_dispatch_study_script(tmp_path: Path) -> None:
    import importlib.util

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        "run_dispatch_study", root / "scripts" / "run_dispatch_study.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path), "--replications", "3"]) == 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "nearest/home" in text and "SYNTHETIC" in text
