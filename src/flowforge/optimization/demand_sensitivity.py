"""Scenario S4: demand sensitivity.

Demand is scaled by a factor (products' ``demand_per_day`` and flows' ``trips_per_day``
together, so they stay consistent). For each factor the optimization is re-run and the layout
that was optimal at nominal demand (S2) is cross-evaluated, giving its regret. Layout ids refer to
the nominal dataset; the scaled dataset only changes volumes, never geometry or routing.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from flowforge.core.config import OptimizationConfig, SlpConfig
from flowforge.core.schemas import FlowForgeDataset
from flowforge.geometry.routing import RoutingNetwork
from flowforge.optimization.cpsat import solve_cpsat
from flowforge.optimization.objective import Assignment, build_cost_model


def scale_demand(ds: FlowForgeDataset, factor: float) -> FlowForgeDataset:
    """Copy of ``ds`` with all demand and flow volumes multiplied by ``factor`` (> 0)."""
    if factor <= 0:
        raise ValueError("demand factor must be positive")
    return ds.model_copy(
        update={
            "products": tuple(
                p.model_copy(update={"demand_per_day": p.demand_per_day * factor})
                for p in ds.products
            ),
            "flows": tuple(
                f.model_copy(update={"trips_per_day": f.trips_per_day * factor}) for f in ds.flows
            ),
        }
    )


@dataclass(frozen=True)
class DemandRow:
    factor: float
    baseline_z: float  # = alpha at every factor when only handling is normalised; see docs
    reopt_assignment: Assignment
    reopt_relocated: tuple[str, ...]
    reopt_z: float
    reopt_status: str
    nominal_s2_z: float  # S2 layout of the nominal demand, evaluated at this demand
    nominal_s2_regret: float  # nominal_s2_z - reopt_z (>= 0 up to rounding)
    reopt_handling_cost_per_day: float
    baseline_handling_cost_per_day: float


def demand_sensitivity(
    ds: FlowForgeDataset,
    opt: OptimizationConfig,
    slp: SlpConfig,
    factors: Iterable[float],
    nominal_s2: Assignment,
    baseline_layout_id: str = "L-S0",
    routing: RoutingNetwork | None = None,
) -> tuple[DemandRow, ...]:
    net = routing or RoutingNetwork(ds.plant, ds.slots)
    rows: list[DemandRow] = []
    for f in factors:
        model = build_cost_model(scale_demand(ds, f), baseline_layout_id, opt, slp, net)
        cs = solve_cpsat(
            model, scale=opt.cost_scale, time_limit_s=opt.solver_time_limit_s, seed=opt.random_seed
        )
        if cs.assignment is None or cs.breakdown is None or cs.status != "OPTIMAL":
            raise RuntimeError(f"factor {f}: CP-SAT status {cs.status}")
        base = model.evaluate(model.baseline)
        nominal = model.evaluate(nominal_s2)
        rows.append(
            DemandRow(
                factor=f,
                baseline_z=base.z_total,
                reopt_assignment=cs.assignment,
                reopt_relocated=cs.breakdown.relocated_departments,
                reopt_z=cs.breakdown.z_total,
                reopt_status=cs.status,
                nominal_s2_z=nominal.z_total,
                nominal_s2_regret=nominal.z_total - cs.breakdown.z_total,
                reopt_handling_cost_per_day=cs.breakdown.handling_cost_per_day,
                baseline_handling_cost_per_day=base.handling_cost_per_day,
            )
        )
    return tuple(rows)
