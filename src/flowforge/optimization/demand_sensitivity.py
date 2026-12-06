"""Scenario S4: demand sensitivity with scenarios taken from the data.

The only demand uncertainty the data declares is the per-family range ``demand_per_day_range``
(the interval each product's demand was drawn from). S4 uses exactly those bounds, no invented
factors:

* ``ALL_LOW`` / ``ALL_HIGH``: every product at the lower / upper bound of its family range.
* ``<FAMILY>_LOW`` / ``<FAMILY>_HIGH``: one family at a bound, all other products at nominal.

A product's flows are scaled by the same ratio as its demand so the dataset stays consistent. For
each scenario the global optimum is re-computed and the nominal S2 layout is cross-evaluated
(regret). Geometry, routing and hard constraints never change.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from flowforge.core.config import FamilySpec, OptimizationConfig
from flowforge.core.schemas import FlowForgeDataset
from flowforge.geometry.routing import RoutingNetwork
from flowforge.optimization.cpsat import solve_cpsat
from flowforge.optimization.objective import Assignment, build_cost_model


def set_demand(ds: FlowForgeDataset, demand_per_day: Mapping[str, float]) -> FlowForgeDataset:
    """Copy of ``ds`` with new demand for some products; their flows scale by the same ratio."""
    known = {p.product_id: p for p in ds.products}
    unknown = set(demand_per_day) - set(known)
    if unknown:
        raise ValueError(f"unknown products: {sorted(unknown)}")
    if any(v <= 0 for v in demand_per_day.values()):
        raise ValueError("demand must be positive")
    ratio = {pid: v / known[pid].demand_per_day for pid, v in demand_per_day.items()}
    return ds.model_copy(
        update={
            "products": tuple(
                p.model_copy(update={"demand_per_day": demand_per_day[p.product_id]})
                if p.product_id in demand_per_day
                else p
                for p in ds.products
            ),
            "flows": tuple(
                f.model_copy(update={"trips_per_day": f.trips_per_day * ratio[f.product_id]})
                if f.product_id in ratio
                else f
                for f in ds.flows
            ),
        }
    )


def demand_scenarios(
    ds: FlowForgeDataset, families: tuple[FamilySpec, ...]
) -> dict[str, dict[str, float]]:
    """Scenario id -> {product_id: demand_per_day}, built from the declared family ranges."""
    by_family = {f.family_id: f.demand_per_day_range for f in families}
    out: dict[str, dict[str, float]] = {}
    for tag, idx in (("LOW", 0), ("HIGH", 1)):
        out[f"ALL_{tag}"] = {p.product_id: float(by_family[p.family][idx]) for p in ds.products}
    for fam in sorted(by_family):
        for tag, idx in (("LOW", 0), ("HIGH", 1)):
            out[f"{fam}_{tag}"] = {
                p.product_id: float(by_family[fam][idx]) for p in ds.products if p.family == fam
            }
    return out


@dataclass(frozen=True)
class DemandRow:
    scenario_id: str
    total_demand_units_per_day: float
    baseline_handling_cost_per_day: float
    reopt_assignment: Assignment
    reopt_relocated: tuple[str, ...]
    reopt_handling_cost_per_day: float
    nominal_s2_handling_cost_per_day: float
    nominal_s2_regret_per_day: float  # nominal S2 minus re-optimized, currency/day (>= 0)
    reopt_status: str


def demand_sensitivity(
    ds: FlowForgeDataset,
    opt: OptimizationConfig,
    scenarios: Mapping[str, Mapping[str, float]],
    nominal_s2: Assignment,
    baseline_layout_id: str = "L-S0",
    routing: RoutingNetwork | None = None,
) -> tuple[DemandRow, ...]:
    net = routing or RoutingNetwork(ds.plant, ds.slots)
    rows: list[DemandRow] = []
    for sid, demand in scenarios.items():
        scaled = set_demand(ds, demand)
        model = build_cost_model(scaled, baseline_layout_id, net)
        cs = solve_cpsat(
            model, scale=opt.cost_scale, time_limit_s=opt.solver_time_limit_s, seed=opt.random_seed
        )
        if cs.assignment is None or cs.breakdown is None or cs.status != "OPTIMAL":
            raise RuntimeError(f"{sid}: CP-SAT status {cs.status}")
        base = model.evaluate(model.baseline)
        nominal = model.evaluate(nominal_s2)
        rows.append(
            DemandRow(
                scenario_id=sid,
                total_demand_units_per_day=sum(p.demand_per_day for p in scaled.products),
                baseline_handling_cost_per_day=base.handling_cost_per_day,
                reopt_assignment=cs.assignment,
                reopt_relocated=cs.breakdown.relocated_departments,
                reopt_handling_cost_per_day=cs.breakdown.handling_cost_per_day,
                nominal_s2_handling_cost_per_day=nominal.handling_cost_per_day,
                nominal_s2_regret_per_day=nominal.handling_cost_per_day
                - cs.breakdown.handling_cost_per_day,
                reopt_status=cs.status,
            )
        )
    return tuple(rows)
