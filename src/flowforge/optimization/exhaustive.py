"""Exhaustive enumeration of feasible assignments: the independent verifier for small instances.

This is NOT a production solver (O(m!/(m-n)!) worst case); it exists to prove or refute what the
heuristic and the CP-SAT model report, and to run weight-sensitivity analyses when the feasible
set is small. Feasibility rules are exactly those of ``CostModel.violations``.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from flowforge.core.units import GEOM_EPS_M
from flowforge.optimization.objective import Assignment, CostModel, ObjectiveBreakdown

TIE_TOLERANCE = 1e-12


def iter_feasible(
    model: CostModel, max_relocations: int | None = None, min_relocations: int = 0
) -> Iterator[Assignment]:
    """Yield every feasible assignment (departments in index order, slots ascending).

    ``max_relocations`` / ``min_relocations`` bound how many departments leave their baseline slot.
    """
    n, m = model.n, model.m
    assign: list[int] = []
    used = [False] * m

    def ok(i: int, k: int) -> bool:
        for j, sj in enumerate(assign):
            if not model.pair_usable(j, i, sj, k):
                return False
        for a, b, gap in model.hard_separations:
            other = b if i == a else a if i == b else None
            if (
                other is not None
                and other < i
                and model.slot_gap[assign[other], k] + GEOM_EPS_M < gap
            ):
                return False
        return True

    def rec(i: int, moved: int) -> Iterator[Assignment]:
        if i == n:
            if moved >= min_relocations:
                yield tuple(assign)
            return
        for k in range(m):
            if used[k] or not model.allowed[i, k]:
                continue
            extra = 1 if k != model.baseline[i] else 0
            if max_relocations is not None and moved + extra > max_relocations:
                continue
            if not ok(i, k):
                continue
            used[k] = True
            assign.append(k)
            yield from rec(i + 1, moved + extra)
            assign.pop()
            used[k] = False

    yield from rec(0, 0)


@dataclass(frozen=True)
class ExhaustiveResult:
    assignment: Assignment | None
    breakdown: ObjectiveBreakdown | None
    feasible_count: int
    optimal_ties: int  # assignments within tolerance of the optimum


def solve_exhaustive(
    model: CostModel, max_relocations: int | None = None, min_relocations: int = 0
) -> ExhaustiveResult:
    """Global optimum by enumeration, deterministic tie-breaking (fewer moves, then slot tuple)."""
    best: Assignment | None = None
    best_z = float("inf")
    best_key: tuple[int, Assignment] | None = None
    count = 0
    ties = 0
    for a in iter_feasible(model, max_relocations, min_relocations):
        count += 1
        z = model.evaluate(a).z_total
        key = model.tie_break_key(a)
        tol = TIE_TOLERANCE * (1.0 + abs(best_z)) if best is not None else 0.0
        if best is None or z < best_z - tol:
            best, best_z, best_key, ties = a, z, key, 1
        elif abs(z - best_z) <= tol:
            ties += 1
            if best_key is not None and key < best_key:
                best, best_key = a, key
    if best is None:
        return ExhaustiveResult(None, None, 0, 0)
    return ExhaustiveResult(best, model.evaluate(best), count, ties)
