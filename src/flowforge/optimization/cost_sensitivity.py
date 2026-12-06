"""Scenario S4-cost: handling-cost sensitivity with scenarios taken from the data.

The data declares, per product family, the range ``handling_cost_per_unit_m_range`` the unit costs
were drawn from. Scenarios use exactly those bounds (no invented factors):
``ALL_LOW`` / ``ALL_HIGH`` (every flow of every family at the bound) and
``<FAMILY>_LOW`` / ``<FAMILY>_HIGH`` (one family at a bound, the rest nominal). Layouts are
re-optimized per scenario and any number of named layouts (for example S2 and the selected S3
point) are cross-evaluated, giving their regret.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from flowforge.core.config import FamilySpec, OptimizationConfig
from flowforge.core.schemas import FlowForgeDataset
from flowforge.geometry.routing import RoutingNetwork
from flowforge.optimization.cpsat import solve_cpsat
from flowforge.optimization.objective import Assignment, build_cost_model


def set_unit_cost(ds: FlowForgeDataset, cost_per_unit_m: Mapping[str, float]) -> FlowForgeDataset:
    """Copy of ``ds`` where every flow of the listed products has the given unit cost."""
    unknown = set(cost_per_unit_m) - {p.product_id for p in ds.products}
    if unknown:
        raise ValueError(f"unknown products: {sorted(unknown)}")
    if any(v <= 0 for v in cost_per_unit_m.values()):
        raise ValueError("unit costs must be positive")
    return ds.model_copy(
        update={
            "flows": tuple(
                f.model_copy(update={"handling_cost_per_unit_m": cost_per_unit_m[f.product_id]})
                if f.product_id in cost_per_unit_m
                else f
                for f in ds.flows
            )
        }
    )


def cost_scenarios(
    ds: FlowForgeDataset, families: tuple[FamilySpec, ...]
) -> dict[str, dict[str, float]]:
    by_family = {f.family_id: f.handling_cost_per_unit_m_range for f in families}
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
class CostRow:
    scenario_id: str
    baseline_cost_per_day: float
    reopt_assignment: Assignment
    reopt_relocated: tuple[str, ...]
    reopt_cost_per_day: float
    layout_cost_per_day: dict[str, float]  # named layout -> cost under this scenario
    layout_regret_per_day: dict[str, float]  # cost - re-optimized cost (>= 0)
    status: str
    # best layout under the relocation limit (when one is given) and its comparison to ``limited``
    limited_cost_per_day: float | None = None
    limited_assignment: Assignment | None = None
    limited_layout_regret_per_day: float | None = None


def cost_sensitivity(
    ds: FlowForgeDataset,
    opt: OptimizationConfig,
    scenarios: Mapping[str, Mapping[str, float]],
    layouts: Mapping[str, Assignment],
    baseline_layout_id: str = "L-S0",
    routing: RoutingNetwork | None = None,
    limited: tuple[str, int] | None = None,
) -> tuple[CostRow, ...]:
    """``limited = (layout name, k)`` also re-optimizes with at most k relocations and reports the
    regret of that named layout against the k-limited optimum."""
    net = routing or RoutingNetwork(ds.plant, ds.slots)
    rows: list[CostRow] = []
    for sid, unit_cost in scenarios.items():
        model = build_cost_model(set_unit_cost(ds, unit_cost), baseline_layout_id, net)
        cs = solve_cpsat(
            model, scale=opt.cost_scale, time_limit_s=opt.solver_time_limit_s, seed=opt.random_seed
        )
        if cs.assignment is None or cs.breakdown is None or cs.status != "OPTIMAL":
            raise RuntimeError(f"{sid}: CP-SAT status {cs.status}")
        best = cs.breakdown.handling_cost_per_day
        lim_cost = lim_assign = lim_regret = None
        if limited is not None:
            name, k = limited
            ck = solve_cpsat(
                model,
                scale=opt.cost_scale,
                time_limit_s=opt.solver_time_limit_s,
                seed=opt.random_seed,
                max_relocations=k,
            )
            if ck.assignment is None or ck.breakdown is None or ck.status != "OPTIMAL":
                raise RuntimeError(f"{sid}: CP-SAT (k={k}) status {ck.status}")
            lim_cost = ck.breakdown.handling_cost_per_day
            lim_assign = ck.assignment
            lim_regret = model.evaluate(layouts[name]).handling_cost_per_day - lim_cost
        cost = {k: model.evaluate(a).handling_cost_per_day for k, a in layouts.items()}
        rows.append(
            CostRow(
                scenario_id=sid,
                baseline_cost_per_day=model.evaluate(model.baseline).handling_cost_per_day,
                reopt_assignment=cs.assignment,
                reopt_relocated=cs.breakdown.relocated_departments,
                reopt_cost_per_day=best,
                layout_cost_per_day=cost,
                layout_regret_per_day={k: v - best for k, v in cost.items()},
                status=cs.status,
                limited_cost_per_day=lim_cost,
                limited_assignment=lim_assign,
                limited_layout_regret_per_day=lim_regret,
            )
        )
    return tuple(rows)
