"""Product-quantity / routing analysis and directed From-To matrices.

Definitions (see docs/mathematical-model.md):
* ``units_per_day[i, j]``  = sum over flows i->j of ``trips_per_day * units_per_trip``  (units/day)
* ``trips_per_day[i, j]``  = sum over flows i->j of ``trips_per_day``                    (trips/day)
* ``handling_cost_per_m_day[i, j]`` = sum of ``units_per_day * handling_cost_per_unit_m``
  (currency/(m*day)); multiplying by a transport distance in metres gives a daily cost.

Physical units, trips and cost rates are kept in separate matrices and never mixed.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from flowforge.core.schemas import FlowForgeDataset

Matrix = NDArray[np.float64]


@dataclass(frozen=True)
class FromToMatrix:
    department_ids: tuple[str, ...]
    units_per_day: Matrix
    trips_per_day: Matrix
    handling_cost_per_m_day: Matrix

    def __post_init__(self) -> None:
        n = len(self.department_ids)
        for m in (self.units_per_day, self.trips_per_day, self.handling_cost_per_m_day):
            if m.shape != (n, n):
                raise ValueError("matrix shape does not match department_ids")
            m.setflags(write=False)

    def index(self, department_id: str) -> int:
        return self.department_ids.index(department_id)

    def units(self, from_id: str, to_id: str) -> float:
        return float(self.units_per_day[self.index(from_id), self.index(to_id)])

    @property
    def total_units_per_day(self) -> float:
        return float(self.units_per_day.sum())

    def symmetric_units_per_day(self) -> Matrix:
        """Undirected flow F_ij + F_ji, stored in both triangles (diagonal is zero)."""
        return np.asarray(self.units_per_day + self.units_per_day.T, dtype=np.float64)

    def to_frame(self, kind: str = "units_per_day") -> pd.DataFrame:
        if kind not in ("units_per_day", "trips_per_day", "handling_cost_per_m_day"):
            raise ValueError(f"unknown matrix kind {kind!r}")
        data: Matrix = getattr(self, kind)
        ids = list(self.department_ids)
        frame = pd.DataFrame(data, index=ids, columns=ids)
        frame.index.name = "from"
        frame.columns.name = "to"
        return frame


def build_from_to(ds: FlowForgeDataset, product_ids: Iterable[str] | None = None) -> FromToMatrix:
    """Aggregate ``ds.flows`` (optionally restricted to some products) into From-To matrices."""
    ids = tuple(sorted(d.department_id for d in ds.departments))
    pos = {d: i for i, d in enumerate(ids)}
    keep = None if product_ids is None else set(product_ids)
    n = len(ids)
    units = np.zeros((n, n))
    trips = np.zeros((n, n))
    cost = np.zeros((n, n))
    for f in ds.flows:
        if keep is not None and f.product_id not in keep:
            continue
        if f.from_id not in pos or f.to_id not in pos:
            raise ValueError(f"flow {f.flow_id} references an unknown department")
        i, j = pos[f.from_id], pos[f.to_id]
        units[i, j] += f.units_per_day
        trips[i, j] += f.trips_per_day
        cost[i, j] += f.units_per_day * f.handling_cost_per_unit_m
    return FromToMatrix(ids, units, trips, cost)


@dataclass(frozen=True)
class DominantFlow:
    from_id: str
    to_id: str
    units_per_day: float
    share: float
    cumulative_share: float


def dominant_flows(ft: FromToMatrix, cumulative_share: float = 0.8) -> tuple[DominantFlow, ...]:
    """Directed flows, largest first, until ``cumulative_share`` of total units/day is covered.

    Ties are broken by (from_id, to_id) so the result is deterministic.
    """
    total = ft.total_units_per_day
    if total <= 0:
        return ()
    edges = [
        (ft.department_ids[i], ft.department_ids[j], float(ft.units_per_day[i, j]))
        for i, j in zip(*np.nonzero(ft.units_per_day), strict=True)
    ]
    edges.sort(key=lambda e: (-e[2], e[0], e[1]))
    out: list[DominantFlow] = []
    cum = 0.0
    for a, b, u in edges:
        if cum >= cumulative_share - 1e-12:
            break
        cum += u / total
        out.append(DominantFlow(a, b, u, u / total, cum))
    return tuple(out)


def product_quantity_analysis(
    ds: FlowForgeDataset, abc_shares: tuple[float, float] = (0.8, 0.95)
) -> pd.DataFrame:
    """P-Q (Pareto) table: demand share, cumulative share and ABC class per product."""
    rows = sorted(ds.products, key=lambda p: (-p.demand_per_day, p.product_id))
    total = sum(p.demand_per_day for p in rows)
    cum = 0.0
    records: list[dict[str, object]] = []
    for p in rows:
        before = cum
        cum += p.demand_per_day / total
        # class is decided by the cumulative share *before* adding the product, so the
        # product that crosses a boundary stays in the higher class
        abc = "A" if before < abc_shares[0] else "B" if before < abc_shares[1] else "C"
        records.append(
            {
                "product_id": p.product_id,
                "family": p.family,
                "demand_per_day": p.demand_per_day,
                "share": p.demand_per_day / total,
                "cumulative_share": cum,
                "abc_class": abc,
            }
        )
    return pd.DataFrame(records)


def product_process_matrix(ds: FlowForgeDataset) -> pd.DataFrame:
    """Product x department matrix: number of routing operations performed (0 = not visited)."""
    depts = sorted(d.department_id for d in ds.departments)
    products = sorted(p.product_id for p in ds.products)
    visits = Counter((r.product_id, r.department_id) for r in ds.routing)
    data = [[visits.get((p, d), 0) for d in depts] for p in products]
    frame = pd.DataFrame(data, index=products, columns=depts)
    frame.index.name = "product_id"
    return frame
