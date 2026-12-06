"""REL chart handling: flow-derived recommendations, comparison with qualitative judgments, weights.

Qualitative engineering judgments (``RelationshipSource.QUALITATIVE``) and flow-derived
recommendations (``RelationshipSource.FLOW_DERIVED``) are kept in separate collections and are
never merged or overwritten. Differences are surfaced for human review instead.
Flow-derived recommendations never produce X: separation needs come from safety/quality
judgment only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations

import numpy as np
from numpy.typing import NDArray

from flowforge.core.config import FlowClosenessThresholds
from flowforge.core.schemas import Closeness, Relationship, RelationshipSource
from flowforge.slp.from_to import FromToMatrix

# Ordinal level used to compare closeness codes. X is deliberately absent: it is not "less
# close than U" but a different kind of statement (separation wanted).
LEVEL: dict[Closeness, int] = {
    Closeness.A: 4,
    Closeness.E: 3,
    Closeness.I: 2,
    Closeness.O: 1,
    Closeness.U: 0,
}


def flow_closeness(ratio: float, thresholds: FlowClosenessThresholds) -> Closeness:
    """Map a flow ratio (symmetric flow / max symmetric flow, in [0, 1]) to A/E/I/O/U."""
    if ratio >= thresholds.a_ratio:
        return Closeness.A
    if ratio >= thresholds.e_ratio:
        return Closeness.E
    if ratio >= thresholds.i_ratio:
        return Closeness.I
    if ratio > 0:
        return Closeness.O
    return Closeness.U


def derive_flow_relationships(
    ft: FromToMatrix, thresholds: FlowClosenessThresholds
) -> tuple[Relationship, ...]:
    """One flow-derived (A/E/I/O/U) recommendation per unordered department pair."""
    sym = ft.symmetric_units_per_day()
    peak = float(sym.max()) if sym.size else 0.0
    out: list[Relationship] = []
    for a, b in combinations(ft.department_ids, 2):
        flow = float(sym[ft.index(a), ft.index(b)])
        ratio = flow / peak if peak > 0 else 0.0
        out.append(
            Relationship(
                relation_id=f"FREL-{a}-{b}",
                department_a=a,
                department_b=b,
                closeness=flow_closeness(ratio, thresholds),
                reason_code="FLOW_RATIO" if flow > 0 else "NO_FLOW",
                reason=f"symmetric flow {flow:.6g} units/day = {ratio:.3f} of the maximum pair",
                source=RelationshipSource.FLOW_DERIVED,
                reviewed=False,
            )
        )
    return tuple(out)


class DiscrepancyKind(StrEnum):
    FLOW_EXCEEDS_JUDGMENT = "flow_exceeds_judgment"
    JUDGMENT_EXCEEDS_FLOW = "judgment_exceeds_flow"
    X_WITH_FLOW = "x_with_flow"


@dataclass(frozen=True)
class RelationshipDiscrepancy:
    department_a: str
    department_b: str
    qualitative: Closeness
    flow_derived: Closeness
    flow_units_per_day: float
    kind: DiscrepancyKind
    level_gap: int  # signed: flow-derived level minus qualitative level (0 for X_WITH_FLOW)


def compare_relationships(
    qualitative: Iterable[Relationship],
    flow_derived: Iterable[Relationship],
    ft: FromToMatrix,
    min_level_gap: int = 2,
) -> tuple[RelationshipDiscrepancy, ...]:
    """Pairs where judgment and flow disagree enough to deserve human review.

    Nothing is changed: this only lists differences. Qualitative X pairs that carry material
    flow are always listed because the separation conflicts with the flow.
    """
    derived = {(r.department_a, r.department_b): r.closeness for r in flow_derived}
    sym = ft.symmetric_units_per_day()
    out: list[RelationshipDiscrepancy] = []
    for q in sorted(qualitative, key=lambda r: (r.department_a, r.department_b)):
        key = (q.department_a, q.department_b)
        if key not in derived:
            continue
        d = derived[key]
        flow = float(sym[ft.index(q.department_a), ft.index(q.department_b)])
        if q.closeness is Closeness.X:
            if flow > 0:
                out.append(
                    RelationshipDiscrepancy(
                        *key, q.closeness, d, flow, DiscrepancyKind.X_WITH_FLOW, 0
                    )
                )
            continue
        gap = LEVEL[d] - LEVEL[q.closeness]
        if abs(gap) < min_level_gap:
            continue
        kind = (
            DiscrepancyKind.FLOW_EXCEEDS_JUDGMENT
            if gap > 0
            else DiscrepancyKind.JUDGMENT_EXCEEDS_FLOW
        )
        out.append(RelationshipDiscrepancy(*key, q.closeness, d, flow, kind, gap))
    return tuple(out)


@dataclass(frozen=True)
class HardSeparation:
    department_a: str
    department_b: str
    min_separation_m: float
    reason_code: str


def hard_constraints(relationships: Iterable[Relationship]) -> tuple[HardSeparation, ...]:
    """Safety/quality exclusions that must be honoured as constraints, never as penalties."""
    return tuple(
        HardSeparation(r.department_a, r.department_b, r.min_separation_m, r.reason_code)
        for r in relationships
        if r.hard_constraint and r.min_separation_m is not None
    )


def pending_review(relationships: Iterable[Relationship]) -> tuple[Relationship, ...]:
    return tuple(r for r in relationships if not r.reviewed)


def mark_reviewed(relationship: Relationship) -> Relationship:
    """Return a copy flagged as human-reviewed. Only call this after a person has reviewed it."""
    return relationship.model_copy(update={"reviewed": True})


def rel_weight_matrix(
    relationships: Iterable[Relationship],
    weights: Mapping[Closeness, float],
    department_ids: tuple[str, ...],
) -> NDArray[np.float64]:
    """Symmetric matrix of numeric REL weights (unlisted pairs and the diagonal are 0)."""
    pos = {d: i for i, d in enumerate(department_ids)}
    m = np.zeros((len(pos), len(pos)))
    for r in relationships:
        i, j = pos[r.department_a], pos[r.department_b]
        m[i, j] = m[j, i] = weights[r.closeness]
    return m
