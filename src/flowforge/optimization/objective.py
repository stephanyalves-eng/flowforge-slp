"""Layout objective and feasibility rules (shared by CRAFT, CP-SAT and verification).

The pipeline uses the data-only objective ``Z = C / C_baseline`` (handling cost per day relative to
the baseline layout). The REL and relocation terms below are optional extensions that need
user-supplied weights/prices; the dataset contains none, so they are disabled (beta = gamma = 0).

Definitions (see docs/mathematical-model.md). With ``s(i)`` the slot of department ``i`` and
``D`` the routed slot-to-slot distance (metres):

* Handling cost per day  ``C = sum_{i<j} (K_ij + K_ji) * D(s(i), s(j))``   (currency/day)
  where ``K_ij`` is the directed cost rate from the From-To matrix (currency/(m*day)).
  ``D`` is symmetric, so both directions share one distance.
* REL penalty            ``P = sum_{i<j} W_ij * D(s(i), s(j))``              (weight*m)
  Positive weights (A, E, I, O) reward closeness; negative weights (X) reward separation.
* Relocation cost        ``R = sum_i r_i * [s(i) != baseline(i)]``           (currency, one-off)
* Objective              ``Z = alpha*H*C/C0 + beta*P/Pn + gamma*R/C0``       (dimensionless)
  ``H`` = horizon in days, ``C0`` = baseline handling cost over the horizon, ``Pn`` =
  ``sum_{i<j} |W_ij| * mean finite slot distance``. Handling and relocation share the scale
  ``C0`` so their trade-off is a real currency comparison over the horizon.

Hard constraints (never traded against cost): slot fit, fixed departments, one department per
slot, hard separations, and finite routed distance for every pair that carries flow or REL weight.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray

from flowforge.core.schemas import Closeness, FlowForgeDataset, LayoutAssignment
from flowforge.core.units import GEOM_EPS_M
from flowforge.geometry.layout import layout_slots, slot_gap_m
from flowforge.geometry.routing import RoutingNetwork
from flowforge.slp.from_to import build_from_to
from flowforge.slp.relationships import rel_weight_matrix
from flowforge.slp.space_requirements import compatible_slots

Matrix = NDArray[np.float64]
Assignment = tuple[int, ...]  # slot index for each department (aligned with department_ids)


@dataclass(frozen=True)
class ObjectiveBreakdown:
    feasible: bool
    violations: tuple[str, ...]
    handling_cost_per_day: float  # currency/day
    handling_cost_horizon: float  # currency over the horizon
    rel_score: float  # weight*m
    relocation_cost: float  # currency, one-off
    relocated_departments: tuple[str, ...]
    z_handling: float
    z_rel: float
    z_relocation: float
    z_total: float  # inf when infeasible


@dataclass(frozen=True)
class CostModel:
    department_ids: tuple[str, ...]
    slot_ids: tuple[str, ...]
    pair_flow_cost: Matrix  # (K_ij + K_ji), currency/(m*day); only i<j used
    distance_m: Matrix  # routed, symmetric, may contain inf
    rel_weight: Matrix  # W_ij symmetric
    allowed: NDArray[np.bool_]  # (n, m) slot fits and fixed departments keep their slot
    baseline: Assignment
    relocation_cost: Matrix  # (n,) one-off currency per department; 0 for fixed
    hard_separations: tuple[tuple[int, int, float], ...]  # (dept a, dept b, min gap m)
    slot_gap: Matrix  # straight-line gap between slot rectangles (m)
    alpha: float
    beta: float
    gamma: float
    horizon_days: float
    handling_norm: float  # C0, currency over the horizon (> 0)
    rel_norm: float  # Pn (0 disables the REL term)

    @property
    def n(self) -> int:
        return len(self.department_ids)

    @property
    def m(self) -> int:
        return len(self.slot_ids)

    # ---- coefficients shared with the CP-SAT model
    def pair_usable(self, i: int, j: int, k: int, q: int) -> bool:
        """False when departments i, j cannot sit in slots k, q (no route but a need to move)."""
        if k == q:
            return False
        if math.isinf(self.distance_m[k, q]):
            a, b = (i, j) if i < j else (j, i)
            return not (self.pair_flow_cost[a, b] > 0 or self.rel_weight[a, b] != 0)
        return True

    def pair_coefficient(self, i: int, j: int, k: int, q: int) -> float:
        """Z contribution of the unordered pair (i<j) placed in slots (k, q)."""
        d = float(self.distance_m[k, q])
        handling = (
            self.alpha * self.horizon_days * self.pair_flow_cost[i, j] * d / self.handling_norm
        )
        rel = self.beta * self.rel_weight[i, j] * d / self.rel_norm if self.rel_norm > 0 else 0.0
        return float(handling + rel)

    def relocation_coefficient(self, i: int) -> float:
        return float(self.gamma * self.relocation_cost[i] / self.handling_norm)

    # ---- feasibility and evaluation
    def violations(self, assign: Assignment) -> tuple[str, ...]:
        out: list[str] = []
        if len(assign) != self.n:
            return (f"assignment has {len(assign)} entries, expected {self.n}",)
        if len(set(assign)) != self.n:
            out.append("two departments share a slot")
        for i, k in enumerate(assign):
            if not 0 <= k < self.m or not self.allowed[i, k]:
                slot = self.slot_ids[k] if 0 <= k < self.m else k
                out.append(f"{self.department_ids[i]} cannot use {slot}")
        if out:
            return tuple(out)
        for a, b, gap in self.hard_separations:
            if self.slot_gap[assign[a], assign[b]] + GEOM_EPS_M < gap:
                out.append(
                    f"hard separation {self.department_ids[a]}/{self.department_ids[b]} "
                    f"{self.slot_gap[assign[a], assign[b]]:.2f} m < {gap:.2f} m"
                )
        for i in range(self.n):
            for j in range(i + 1, self.n):
                if not self.pair_usable(i, j, assign[i], assign[j]):
                    out.append(
                        f"no route between {self.department_ids[i]} and {self.department_ids[j]}"
                    )
        return tuple(out)

    def relocations(self, assign: Assignment) -> tuple[int, ...]:
        return tuple(i for i in range(self.n) if assign[i] != self.baseline[i])

    def evaluate(self, assign: Assignment) -> ObjectiveBreakdown:
        viol = self.violations(assign)
        moved = self.relocations(assign) if len(assign) == self.n else ()
        if viol:
            return ObjectiveBreakdown(
                False,
                viol,
                math.inf,
                math.inf,
                math.inf,
                math.inf,
                tuple(self.department_ids[i] for i in moved),
                math.inf,
                math.inf,
                math.inf,
                math.inf,
            )
        handling = rel = 0.0
        for i in range(self.n):
            for j in range(i + 1, self.n):
                d = float(self.distance_m[assign[i], assign[j]])
                if math.isinf(d):  # allowed only when the pair carries no flow and no weight
                    continue
                handling += float(self.pair_flow_cost[i, j]) * d
                rel += float(self.rel_weight[i, j]) * d
        reloc = float(sum(self.relocation_cost[i] for i in moved))
        horizon_cost = handling * self.horizon_days
        z_h = self.alpha * horizon_cost / self.handling_norm
        z_r = self.beta * rel / self.rel_norm if self.rel_norm > 0 else 0.0
        z_m = self.gamma * reloc / self.handling_norm
        return ObjectiveBreakdown(
            True,
            (),
            handling,
            horizon_cost,
            rel,
            reloc,
            tuple(self.department_ids[i] for i in moved),
            z_h,
            z_r,
            z_m,
            z_h + z_r + z_m,
        )

    def tie_break_key(self, assign: Assignment) -> tuple[int, Assignment]:
        """Deterministic canonical preference among equal objectives: fewer moves, then the
        lexicographically smallest slot-index tuple."""
        return (len(self.relocations(assign)), assign)


def with_weights(model: CostModel, alpha: float, beta: float, gamma: float) -> CostModel:
    """Copy of ``model`` with different objective weights (normalizers are unchanged)."""
    return replace(model, alpha=alpha, beta=beta, gamma=gamma)


def _freeze(a: Matrix) -> Matrix:
    a.setflags(write=False)
    return a


def build_cost_model(
    ds: FlowForgeDataset,
    baseline_layout_id: str,
    routing: RoutingNetwork | None = None,
    *,
    beta: float = 0.0,
    gamma: float = 0.0,
    rel_weights: Mapping[Closeness, float] | None = None,
    relocation_cost_per_m2: float = 0.0,
    horizon_days: float = 1.0,
) -> CostModel:
    """Build the cost model of ``ds`` with ``baseline_layout_id`` as the reference layout.

    Default (data-only) model: ``Z = handling cost per day / baseline handling cost per day``.
    The REL term (``beta`` with user-supplied ``rel_weights``) and the relocation term (``gamma``
    with a user-supplied price per m2 and horizon) are optional extensions; no value for them is
    contained in the data, so the pipeline never enables them.
    """
    ft = build_from_to(ds)
    ids = ft.department_ids
    slot_ids = tuple(s.slot_id for s in ds.slots)
    slots = list(ds.slots)
    net = routing or RoutingNetwork(ds.plant, ds.slots)

    k_dir = ft.handling_cost_per_m_day
    pair_cost = _freeze(np.asarray(k_dir + k_dir.T, dtype=np.float64))
    dist = _freeze(net.matrix(slot_ids))
    gap = _freeze(np.array([[slot_gap_m(a, b) for b in slots] for a in slots], dtype=np.float64))
    if beta > 0 and rel_weights is None:
        raise ValueError("beta > 0 requires rel_weights")
    weights = _freeze(
        rel_weight_matrix(ds.relationships, rel_weights, ids)
        if rel_weights is not None
        else np.zeros((len(ids), len(ids)))
    )

    compat = compatible_slots(ds, baseline_layout_id)
    slot_pos = {sid: k for k, sid in enumerate(slot_ids)}
    allowed = np.zeros((len(ids), len(slot_ids)), dtype=bool)
    for i, d in enumerate(ids):
        for sid in compat[d]:
            allowed[i, slot_pos[sid]] = True
    allowed.setflags(write=False)

    base_slots = layout_slots(ds, baseline_layout_id)
    baseline = tuple(slot_pos[base_slots[d].slot_id] for d in ids)

    dept = {d.department_id: d for d in ds.departments}
    reloc = _freeze(
        np.array([0.0 if dept[d].fixed else relocation_cost_per_m2 * dept[d].area_m2 for d in ids])
    )
    pos = {d: i for i, d in enumerate(ids)}
    hard = tuple(
        (pos[r.department_a], pos[r.department_b], float(r.min_separation_m))
        for r in ds.relationships
        if r.hard_constraint and r.min_separation_m is not None
    )

    n = len(ids)
    c0 = horizon_days * sum(
        float(pair_cost[i, j]) * float(dist[baseline[i], baseline[j]])
        for i in range(n)
        for j in range(i + 1, n)
    )
    if not math.isfinite(c0) or c0 <= 0:
        raise ValueError("baseline handling cost must be positive and finite to normalize")
    finite = dist[np.isfinite(dist) & (dist > 0)]
    mean_d = float(finite.mean()) if finite.size else 0.0
    pn = float(sum(abs(weights[i, j]) for i in range(n) for j in range(i + 1, n))) * mean_d

    return CostModel(
        department_ids=ids,
        slot_ids=slot_ids,
        pair_flow_cost=pair_cost,
        distance_m=dist,
        rel_weight=weights,
        allowed=allowed,
        baseline=baseline,
        relocation_cost=reloc,
        hard_separations=hard,
        slot_gap=gap,
        alpha=1.0,
        beta=beta,
        gamma=gamma,
        horizon_days=horizon_days,
        handling_norm=c0,
        rel_norm=pn,
    )


def assignment_rows(
    model: CostModel, assign: Assignment, layout_id: str, scenario_id: str
) -> tuple[LayoutAssignment, ...]:
    return tuple(
        LayoutAssignment(
            layout_id=layout_id,
            scenario_id=scenario_id,
            department_id=model.department_ids[i],
            slot_id=model.slot_ids[k],
        )
        for i, k in enumerate(assign)
    )
