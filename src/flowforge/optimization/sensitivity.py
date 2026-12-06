"""Weight-sensitivity analysis of the composite objective.

For each (alpha, beta, gamma) the global optimum is found by exhaustive enumeration (small
instances only) and compared with the CRAFT result from the baseline. This shows how much the
chosen layout depends on the unvalidated weights and where CRAFT gets stuck.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from flowforge.optimization.craft import run_craft
from flowforge.optimization.exhaustive import solve_exhaustive
from flowforge.optimization.objective import Assignment, CostModel, with_weights


@dataclass(frozen=True)
class SensitivityRow:
    alpha: float
    beta: float
    gamma: float
    optimal_assignment: Assignment
    optimal_objective: float
    optimal_relocated: tuple[str, ...]
    optimal_handling_cost_per_day: float
    craft_objective: float
    craft_relocated: tuple[str, ...]
    craft_gap_to_optimum: float  # craft_objective - optimal_objective (>= 0)
    same_layout_as_reference: bool  # optimum equals the optimum at the first grid point


def weight_sensitivity(
    model: CostModel,
    alphas: Iterable[float],
    betas: Iterable[float],
    gammas: Iterable[float],
    max_iterations: int = 100,
) -> tuple[SensitivityRow, ...]:
    rows: list[SensitivityRow] = []
    reference: Assignment | None = None
    for a in alphas:
        for b in betas:
            for g in gammas:
                m = with_weights(model, a, b, g)
                ex = solve_exhaustive(m)
                if ex.assignment is None or ex.breakdown is None:
                    raise ValueError("no feasible assignment")
                craft = run_craft(m, max_iterations=max_iterations)
                if reference is None:
                    reference = ex.assignment
                rows.append(
                    SensitivityRow(
                        alpha=a,
                        beta=b,
                        gamma=g,
                        optimal_assignment=ex.assignment,
                        optimal_objective=ex.breakdown.z_total,
                        optimal_relocated=ex.breakdown.relocated_departments,
                        optimal_handling_cost_per_day=ex.breakdown.handling_cost_per_day,
                        craft_objective=craft.breakdown.z_total,
                        craft_relocated=craft.breakdown.relocated_departments,
                        craft_gap_to_optimum=craft.breakdown.z_total - ex.breakdown.z_total,
                        same_layout_as_reference=ex.assignment == reference,
                    )
                )
    return tuple(rows)
