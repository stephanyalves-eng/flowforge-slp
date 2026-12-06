"""CRAFT-style improvement heuristic (pairwise exchange, steepest descent).

Starting from a feasible layout, repeatedly evaluate every feasible move and apply the one with the
largest objective decrease:

* swap the slots of two departments (the classic CRAFT exchange), and
* relocate one department to an empty slot (an extension needed because spare slots exist).

A move is accepted only if it keeps every hard constraint and strictly lowers the objective.
The search stops at a local optimum (no improving move). It always terminates because every
accepted move strictly lowers the objective over a finite set; ``max_iterations`` is optional.
The procedure is deterministic (no randomness, so no seed): ties are broken by the canonical
key (fewer relocations, then lexicographic slot tuple) and then by move order.

It does NOT guarantee a global optimum. The result is a local optimum of this neighbourhood.
"""

from __future__ import annotations

from dataclasses import dataclass

from flowforge.optimization.objective import Assignment, CostModel, ObjectiveBreakdown

IMPROVEMENT_TOLERANCE = 1e-12


@dataclass(frozen=True)
class CraftStep:
    iteration: int
    move: str
    z_before: float
    z_after: float


@dataclass(frozen=True)
class CraftResult:
    assignment: Assignment
    breakdown: ObjectiveBreakdown
    history: tuple[CraftStep, ...]
    iterations: int
    evaluations: int
    stop_reason: str  # "local_optimum" | "max_iterations"


def run_craft(
    model: CostModel, start: Assignment | None = None, max_iterations: int | None = None
) -> CraftResult:
    current = start if start is not None else model.baseline
    cur_eval = model.evaluate(current)
    if not cur_eval.feasible:
        raise ValueError(f"CRAFT start layout is infeasible: {cur_eval.violations}")

    history: list[CraftStep] = []
    evaluations = 1
    stop = "max_iterations"
    it = 0
    while max_iterations is None or it < max_iterations:
        it += 1
        best: tuple[float, tuple[int, Assignment], str, Assignment] | None = None
        used = set(current)
        candidates: list[tuple[str, Assignment]] = []
        for i in range(model.n):
            for j in range(i + 1, model.n):
                swapped = list(current)
                swapped[i], swapped[j] = swapped[j], swapped[i]
                label = f"swap {model.department_ids[i]}<->{model.department_ids[j]}"
                candidates.append((label, tuple(swapped)))
            for k in range(model.m):
                if k in used:
                    continue
                moved = list(current)
                moved[i] = k
                label = f"relocate {model.department_ids[i]}->{model.slot_ids[k]}"
                candidates.append((label, tuple(moved)))
        for label, cand in candidates:
            ev = model.evaluate(cand)
            evaluations += 1
            if not ev.feasible:
                continue
            key = model.tie_break_key(cand)
            if (
                best is None
                or ev.z_total < best[0] - IMPROVEMENT_TOLERANCE
                or (abs(ev.z_total - best[0]) <= IMPROVEMENT_TOLERANCE and key < best[1])
            ):
                best = (ev.z_total, key, label, cand)
        if best is None or best[0] >= cur_eval.z_total - IMPROVEMENT_TOLERANCE:
            stop = "local_optimum"
            break
        history.append(CraftStep(it, best[2], cur_eval.z_total, best[0]))
        current = best[3]
        cur_eval = model.evaluate(current)
    return CraftResult(current, cur_eval, tuple(history), len(history), evaluations, stop)
