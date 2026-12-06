"""Vehicle travel distance: loaded legs (from the flows) and expected empty legs.

The handling-cost objective only sees loaded movement. Vehicles also drive empty from the place
of their last drop-off to the next pickup. With first-idle (longest-idle) dispatch and a lightly
loaded fleet, the vehicle assigned to a move stands where an earlier, unrelated move ended, so
the drop-off department ``j`` of that earlier move and the pickup department ``a`` of the new move
are independent draws from the flow data::

    P(drop at j) = in_j / T,   P(pickup at a) = out_a / T
    expected empty metres per day = sum_{j,a} (in_j * out_a / T) * D(s(j), s(a))

``in_j`` / ``out_a`` are trips per day arriving at / leaving department ``j`` / ``a`` and ``T`` the
total trips per day, all from the dataset flows. No parameter is added. This is a closed-form
estimate (validated against the simulation in ``scripts/run_transport_study.py``), exact only
under the independence assumption. Both parts are quadratic-assignment terms of the same form as
the handling cost, so the total vehicle distance can be minimized with the same CP-SAT model.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray

from flowforge.core.schemas import FlowForgeDataset
from flowforge.geometry.routing import RoutingNetwork
from flowforge.optimization.objective import Assignment, CostModel, build_cost_model

Matrix = NDArray[np.float64]


@dataclass(frozen=True)
class TransportWeights:
    department_ids: tuple[str, ...]
    loaded: Matrix  # unordered pair weight: trips/day in both directions (i<j used)
    empty: Matrix  # unordered pair weight: expected empty trips/day between the pair (i<j used)
    trips_per_day: float


def transport_weights(ds: FlowForgeDataset, department_ids: tuple[str, ...]) -> TransportWeights:
    pos = {d: i for i, d in enumerate(department_ids)}
    n = len(department_ids)
    trips = np.zeros((n, n))
    for f in ds.flows:
        trips[pos[f.from_id], pos[f.to_id]] += f.trips_per_day
    total = float(trips.sum())
    if total <= 0:
        raise ValueError("no flows: vehicle travel is undefined")
    inflow, outflow = trips.sum(axis=0), trips.sum(axis=1)
    directed_empty = np.outer(inflow, outflow) / total  # (drop j, pickup a)
    np.fill_diagonal(directed_empty, 0.0)  # same department: no empty leg
    return TransportWeights(
        department_ids=department_ids,
        loaded=np.asarray(trips + trips.T, dtype=np.float64),
        empty=np.asarray(directed_empty + directed_empty.T, dtype=np.float64),
        trips_per_day=total,
    )


def metres_per_day(model: CostModel, weights: Matrix, assign: Assignment) -> float:
    total = 0.0
    for i in range(model.n):
        for j in range(i + 1, model.n):
            if weights[i, j] > 0:
                total += float(weights[i, j]) * float(model.distance_m[assign[i], assign[j]])
    return total


@dataclass(frozen=True)
class VehicleDistance:
    loaded_m_per_day: float
    empty_m_per_day: float

    @property
    def total_m_per_day(self) -> float:
        return self.loaded_m_per_day + self.empty_m_per_day


def vehicle_distance(model: CostModel, w: TransportWeights, assign: Assignment) -> VehicleDistance:
    return VehicleDistance(
        metres_per_day(model, w.loaded, assign), metres_per_day(model, w.empty, assign)
    )


def build_vehicle_distance_model(
    ds: FlowForgeDataset, baseline_layout_id: str, routing: RoutingNetwork | None = None
) -> tuple[CostModel, TransportWeights]:
    """Cost model whose 'handling cost' is total vehicle metres per day (loaded + empty)."""
    base = build_cost_model(ds, baseline_layout_id, routing)
    w = transport_weights(ds, base.department_ids)
    pair = np.asarray(w.loaded + w.empty, dtype=np.float64)
    pair.setflags(write=False)
    c0 = sum(
        float(pair[i, j]) * float(base.distance_m[base.baseline[i], base.baseline[j]])
        for i in range(base.n)
        for j in range(i + 1, base.n)
        if pair[i, j] > 0
    )
    return replace(base, pair_flow_cost=pair, handling_norm=c0), w
