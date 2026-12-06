"""OR-Tools CP-SAT assignment model with exactly linearized pairwise costs.

Variables
---------
``x[i,k]`` binary: department ``i`` in slot ``k`` (only for slots the department may use).
``y[i,j,k,q]`` binary (``i < j``): department ``i`` in slot ``k`` AND ``j`` in slot ``q``.

Constraints
-----------
* ``sum_k x[i,k] = 1`` and ``sum_i x[i,k] <= 1``.
* Linearization of the product ``x[i,k] * x[j,q]`` by the marginal equalities
  ``sum_l y[i,j,k,q] = x[i,k]``  and  ``sum_k y[i,j,k,q] = x[j,q]``.
  Given one-hot ``x`` these force ``y[i,j,k,q] = 1`` exactly for the chosen slot pair and 0
  otherwise, whatever the sign of the cost coefficient (REL weights can be negative).
* Hard separations forbid slot pairs closer than the required gap; slot pairs without a route
  (infinite distance) are not created for pairs that carry flow or REL weight.
* Optional bounds on the number of relocated departments (low-disruption scenario).

Objective
---------
Coefficients are the exact floats of ``CostModel`` rounded to integers after multiplying by
``scale``. CP-SAT therefore proves optimality of the *integer-scaled* model. The true float
objective of the returned layout is recomputed with ``CostModel.evaluate`` and differs from the
solver's by at most ``rounding_error_bound``. A second solve (``tie_break``) fixes the objective
at its optimum and minimizes a canonical key (fewer moves, then smallest slot tuple), so equal
optima give one deterministic answer. ``num_workers=1`` and a fixed seed keep runs reproducible.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from ortools.sat.python import cp_model

from flowforge.core.units import GEOM_EPS_M
from flowforge.optimization.objective import Assignment, CostModel, ObjectiveBreakdown


@dataclass(frozen=True)
class CpSatResult:
    status: str  # OPTIMAL | FEASIBLE | INFEASIBLE | UNKNOWN | MODEL_INVALID
    assignment: Assignment | None
    breakdown: ObjectiveBreakdown | None  # exact float objective of the returned layout
    solver_objective: float | None  # objective of the scaled integer model, divided by scale
    best_bound: float | None
    gap: float | None  # (objective - bound) / max(|objective|, tiny); 0 when proven optimal
    runtime_s: float
    proven_optimal_scaled_model: bool
    rounding_error_bound: float
    tie_broken: bool
    n_assignment_vars: int
    n_pair_vars: int
    max_relocations: int | None


def solve_cpsat(
    model: CostModel,
    *,
    scale: int = 1_000_000,
    time_limit_s: float = 60.0,
    seed: int = 0,
    max_relocations: int | None = None,
    min_relocations: int = 0,
    tie_break: bool = True,
) -> CpSatResult:
    t0 = time.perf_counter()
    n, m = model.n, model.m
    cp = cp_model.CpModel()

    x: dict[tuple[int, int], cp_model.IntVar] = {}
    for i in range(n):
        for k in range(m):
            if model.allowed[i, k]:
                x[i, k] = cp.new_bool_var(f"x_{i}_{k}")
    for i in range(n):
        slots_i = [x[i, k] for k in range(m) if (i, k) in x]
        if not slots_i:
            return _empty(model, "INFEASIBLE", t0, len(x), 0, max_relocations)
        cp.add_exactly_one(slots_i)
    for k in range(m):
        users = [x[i, k] for i in range(n) if (i, k) in x]
        if len(users) > 1:
            cp.add_at_most_one(users)

    for a, b, gap in model.hard_separations:
        for k in range(m):
            for q in range(m):
                if (
                    k != q
                    and (a, k) in x
                    and (b, q) in x
                    and model.slot_gap[k, q] + GEOM_EPS_M < gap
                ):
                    cp.add_bool_or([x[a, k].Not(), x[b, q].Not()])

    objective_terms: list[tuple[cp_model.IntVar, int]] = []
    n_terms = 0
    n_pair_vars = 0
    for i in range(n):
        for j in range(i + 1, n):
            if model.pair_flow_cost[i, j] == 0 and model.rel_weight[i, j] == 0:
                continue  # the pair has no cost and no routing need
            y: dict[tuple[int, int], cp_model.IntVar] = {}
            for k in range(m):
                for q in range(m):
                    if (i, k) in x and (j, q) in x and model.pair_usable(i, j, k, q):
                        y[k, q] = cp.new_bool_var(f"y_{i}_{j}_{k}_{q}")
            n_pair_vars += len(y)
            for k in range(m):
                if (i, k) in x:
                    cp.add(sum(v for (kk, _), v in y.items() if kk == k) == x[i, k])
            for q in range(m):
                if (j, q) in x:
                    cp.add(sum(v for (_, ll), v in y.items() if ll == q) == x[j, q])
            for (k, q), var in y.items():
                coef = round(model.pair_coefficient(i, j, k, q) * scale)
                if coef != 0:
                    objective_terms.append((var, coef))
            n_terms += 1

    const = 0
    for i in range(n):
        c = round(model.relocation_coefficient(i) * scale)
        base = model.baseline[i]
        if c != 0 and (i, base) in x:
            const += c  # cost applies unless the department stays: c * (1 - x[i, base])
            objective_terms.append((x[i, base], -c))
            n_terms += 1

    if max_relocations is not None:
        stay = [x[i, model.baseline[i]] for i in range(n) if (i, model.baseline[i]) in x]
        cp.add(sum(stay) >= n - max_relocations)
    if min_relocations > 0:
        cp.add(
            sum(x[i, model.baseline[i]] for i in range(n) if (i, model.baseline[i]) in x)
            <= n - min_relocations
        )

    objective = (
        cp_model.LinearExpr.WeightedSum(
            [v for v, _ in objective_terms], [c for _, c in objective_terms]
        )
        + const
    )
    cp.minimize(objective)

    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = seed
    solver.parameters.max_time_in_seconds = time_limit_s
    status = solver.Solve(cp)
    name = solver.StatusName(status)
    if name not in ("OPTIMAL", "FEASIBLE"):
        return _empty(model, name, t0, len(x), n_pair_vars, max_relocations)

    solver_obj = solver.ObjectiveValue() / scale
    bound = solver.BestObjectiveBound() / scale
    proven = name == "OPTIMAL"
    tie_broken = False

    def extract(s: cp_model.CpSolver) -> Assignment:
        out: list[int] = []
        for i in range(n):
            out.append(next(k for k in range(m) if (i, k) in x and s.Value(x[i, k]) == 1))
        return tuple(out)

    assign = extract(solver)

    if proven and tie_break:
        best_int = round(solver.ObjectiveValue())
        cp.add(objective <= best_int)
        weights: list[int] = []
        key_vars: list[cp_model.IntVar] = []
        for (i, k), var in x.items():
            moved = 1 if k != model.baseline[i] else 0
            weights.append(k * m ** (n - 1 - i) + moved * m**n)
            key_vars.append(var)
        cp.minimize(cp_model.LinearExpr.WeightedSum(key_vars, weights))
        remaining = max(time_limit_s - (time.perf_counter() - t0), 1.0)
        solver.parameters.max_time_in_seconds = remaining
        status2 = solver.Solve(cp)
        if solver.StatusName(status2) == "OPTIMAL":
            assign = extract(solver)
            tie_broken = True

    breakdown = model.evaluate(assign)
    gap = 0.0 if proven else max(solver_obj - bound, 0.0) / max(abs(solver_obj), 1e-12)
    return CpSatResult(
        status=name,
        assignment=assign,
        breakdown=breakdown,
        solver_objective=solver_obj,
        best_bound=bound,
        gap=gap,
        runtime_s=time.perf_counter() - t0,
        proven_optimal_scaled_model=proven,
        rounding_error_bound=0.5 * n_terms / scale,
        tie_broken=tie_broken,
        n_assignment_vars=len(x),
        n_pair_vars=n_pair_vars,
        max_relocations=max_relocations,
    )


def _empty(
    model: CostModel,
    status: str,
    t0: float,
    n_x: int,
    n_y: int,
    max_relocations: int | None,
) -> CpSatResult:
    return CpSatResult(
        status=status,
        assignment=None,
        breakdown=None,
        solver_objective=None,
        best_bound=None,
        gap=None,
        runtime_s=time.perf_counter() - t0,
        proven_optimal_scaled_model=False,
        rounding_error_bound=0.0,
        tie_broken=False,
        n_assignment_vars=n_x,
        n_pair_vars=n_y,
        max_relocations=max_relocations,
    )
