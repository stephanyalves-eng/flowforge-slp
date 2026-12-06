"""Scenarios S0-S3 from dataset information only.

* S0  baseline layout (reference).
* S1  CRAFT improvement from S0 (heuristic, local optimum only).
* S2  CP-SAT global minimum of handling cost per day.
* S3-K<k>  the relocation/cost frontier: best layout with at most ``k`` relocated departments,
  for every ``k`` below the number of moves S2 needs. No budget ``k`` is chosen: every distinct
  frontier point is reported, so the decision between cost and disruption stays with the reader.

The objective is the handling cost per day (flows, cost per unit-metre, routed distances) divided by
the baseline value. Hard constraints come from the dataset. No weights, prices or horizons are used.
Disruption is measured with data only: number of relocated departments and relocated floor area.

Optimality claims are never inflated: S0 ``not_applicable``; S1 ``local_optimum_only``; S2 and S3
``proven_optimal_scaled_model`` only when CP-SAT returned OPTIMAL (proof for the integer-scaled
model, see ``rounding_error_bound``); ``verified_by_enumeration`` records an independent exhaustive
check whenever the feasible set is small enough.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

import flowforge
from flowforge.core.config import OptimizationConfig
from flowforge.core.provenance import config_hash
from flowforge.core.schemas import Experiment, FlowForgeDataset, LayoutAssignment
from flowforge.core.validation import ValidationIssue
from flowforge.geometry.constraints import check_layout
from flowforge.geometry.routing import DISTANCE_METHOD_ROUTED, RoutingNetwork
from flowforge.optimization.cpsat import solve_cpsat
from flowforge.optimization.craft import run_craft
from flowforge.optimization.exhaustive import solve_exhaustive
from flowforge.optimization.objective import (
    Assignment,
    CostModel,
    ObjectiveBreakdown,
    assignment_rows,
    build_cost_model,
)
from flowforge.slp.space_requirements import count_feasible_assignments

ENUMERATION_LIMIT = 50_000  # verify by enumeration only if at most this many assignments exist


@dataclass(frozen=True)
class SolverRecord:
    method: str  # baseline | craft | cp-sat
    status: str  # e.g. BASELINE, LOCAL_OPTIMUM, OPTIMAL, FEASIBLE
    optimality_claim: str  # not_applicable | local_optimum_only | proven_optimal_scaled_model | ...
    objective: float  # exact objective of the layout (CostModel.evaluate)
    best_bound: float | None
    gap: float | None
    runtime_s: float
    iterations: int | None
    rounding_error_bound: float | None
    verified_by_enumeration: bool | None  # None: not attempted (feasible set too large)
    enumeration_best_objective: float | None
    notes: str = ""


@dataclass(frozen=True)
class ScenarioResult:
    scenario_id: str
    description: str
    layout_id: str
    assignment: Assignment
    rows: tuple[LayoutAssignment, ...]
    breakdown: ObjectiveBreakdown
    relocated_area_m2: float
    solver: SolverRecord
    geometry_issues: tuple[ValidationIssue, ...]
    experiment: Experiment

    @property
    def feasible(self) -> bool:
        return self.breakdown.feasible and not self.geometry_issues


@dataclass(frozen=True)
class ScenarioSet:
    model: CostModel
    results: tuple[ScenarioResult, ...]
    distance_method: str
    baseline_layout_id: str

    def get(self, scenario_id: str) -> ScenarioResult:
        return next(r for r in self.results if r.scenario_id == scenario_id)

    def selected_s3(self, budget: int | None) -> ScenarioResult | None:
        """The frontier point chosen by the owner: the S3-K<k> with the largest k <= budget."""
        if budget is None:
            return None
        ks = {
            int(r.scenario_id.removeprefix("S3-K")): r
            for r in self.results
            if r.scenario_id.startswith("S3-K")
        }
        eligible = [k for k in ks if k <= budget]
        return ks[max(eligible)] if eligible else None

    def dataset_with_layouts(self, ds: FlowForgeDataset) -> FlowForgeDataset:
        """Copy of ``ds`` holding the baseline plus one layout per scenario (no duplicates)."""
        existing = {a.layout_id for a in ds.layouts}
        extra = tuple(row for r in self.results if r.layout_id not in existing for row in r.rows)
        return ds.model_copy(update={"layouts": ds.layouts + extra})


def _experiment(
    ds: FlowForgeDataset,
    opt: OptimizationConfig,
    scenario_id: str,
    layout_id: str,
    method: str,
    params: dict[str, object],
) -> Experiment:
    payload = {
        "dataset_config_hash": ds.provenance.config_hash,
        "optimization": opt.model_dump(mode="json"),
        "scenario": scenario_id,
        "method": method,
        "params": params,
    }
    return Experiment(
        experiment_id=f"EXP-OPT-{scenario_id}",
        scenario_id=scenario_id,
        layout_id=layout_id,
        config_hash=config_hash(payload),
        seed_set=(opt.random_seed,),
        model_version=flowforge.__version__,
        created_at=ds.provenance.generated_at,  # fixed (not wall clock) for reproducible output
        solver_params={"method": method, **params},
    )


def _verify(model: CostModel, max_reloc: int | None) -> float | None:
    ex = solve_exhaustive(model, max_reloc, 0)
    return ex.breakdown.z_total if ex.breakdown is not None else None


def run_scenarios(
    ds: FlowForgeDataset,
    opt: OptimizationConfig,
    baseline_layout_id: str = "L-S0",
    routing: RoutingNetwork | None = None,
    verify: bool = True,
) -> ScenarioSet:
    net = routing or RoutingNetwork(ds.plant, ds.slots)
    model = build_cost_model(ds, baseline_layout_id, net)
    area = {d.department_id: d.area_m2 for d in ds.departments}

    _, truncated = count_feasible_assignments(ds, baseline_layout_id, ENUMERATION_LIMIT)
    enumerable = verify and not truncated

    def finish(
        scenario_id: str,
        description: str,
        assign: Assignment,
        solver: SolverRecord,
        method: str,
        params: dict[str, object],
    ) -> ScenarioResult:
        layout_id = f"L-{scenario_id}"
        rows = assignment_rows(model, assign, layout_id, scenario_id)
        trial = (
            ds.model_copy(update={"layouts": ds.layouts + rows})
            if layout_id != baseline_layout_id
            else ds
        )
        issues = tuple(check_layout(trial, layout_id, baseline_layout_id))
        breakdown = model.evaluate(assign)
        return ScenarioResult(
            scenario_id=scenario_id,
            description=description,
            layout_id=layout_id,
            assignment=assign,
            rows=rows,
            breakdown=breakdown,
            relocated_area_m2=sum(area[d] for d in breakdown.relocated_departments),
            solver=solver,
            geometry_issues=issues,
            experiment=_experiment(ds, opt, scenario_id, layout_id, method, params),
        )

    results: list[ScenarioResult] = []

    b0 = model.evaluate(model.baseline)
    results.append(
        finish(
            "S0",
            "Baseline layout (reference)",
            model.baseline,
            SolverRecord(
                "baseline",
                "BASELINE",
                "not_applicable",
                b0.z_total,
                None,
                None,
                0.0,
                None,
                None,
                None,
                None,
                "initial layout; not optimized",
            ),
            "baseline",
            {},
        )
    )

    t0 = time.perf_counter()
    craft = run_craft(model)
    results.append(
        finish(
            "S1",
            "CRAFT pairwise-exchange improvement from S0",
            craft.assignment,
            SolverRecord(
                "craft",
                craft.stop_reason.upper(),
                "local_optimum_only",
                craft.breakdown.z_total,
                None,
                None,
                time.perf_counter() - t0,
                craft.iterations,
                None,
                None,
                None,
                "heuristic; local optimum of swap/relocate neighbourhood; no global guarantee",
            ),
            "craft",
            {},
        )
    )

    def cpsat_scenario(sid: str, desc: str, cap: int | None) -> ScenarioResult:
        cs = solve_cpsat(
            model,
            scale=opt.cost_scale,
            time_limit_s=opt.solver_time_limit_s,
            seed=opt.random_seed,
            max_relocations=cap,
        )
        if cs.assignment is None or cs.breakdown is None:
            raise RuntimeError(f"{sid}: CP-SAT returned status {cs.status} without a layout")
        verified: bool | None = None
        enum_best: float | None = None
        if enumerable and cs.proven_optimal_scaled_model:
            enum_best = _verify(model, cap)
            verified = enum_best is not None and math.isclose(
                enum_best, cs.breakdown.z_total, abs_tol=2 * cs.rounding_error_bound + 1e-9
            )
        claim = "proven_optimal_scaled_model" if cs.proven_optimal_scaled_model else "not_proven"
        return finish(
            sid,
            desc,
            cs.assignment,
            SolverRecord(
                "cp-sat",
                cs.status,
                claim,
                cs.breakdown.z_total,
                cs.best_bound,
                cs.gap,
                cs.runtime_s,
                None,
                cs.rounding_error_bound,
                verified,
                enum_best,
                f"{cs.n_assignment_vars} assignment vars, {cs.n_pair_vars} pair vars; "
                f"tie-break={'on' if cs.tie_broken else 'off'}",
            ),
            "cp-sat",
            {
                "max_relocations": cap,
                "scale": opt.cost_scale,
                "time_limit_s": opt.solver_time_limit_s,
            },
        )

    s2 = cpsat_scenario("S2", "CP-SAT global minimum of handling cost per day", None)
    results.append(s2)

    # Relocation/cost frontier: best layout with at most k relocations, for k below S2's moves.
    seen: set[Assignment] = {model.baseline, s2.assignment}
    for k in range(1, len(s2.breakdown.relocated_departments)):
        point = cpsat_scenario(
            f"S3-K{k}", f"CP-SAT best layout with at most {k} relocated department(s)", k
        )
        if point.assignment in seen:
            continue  # same layout as a cheaper or the global point: nothing new on the frontier
        seen.add(point.assignment)
        results.append(point)

    return ScenarioSet(model, tuple(results), DISTANCE_METHOD_ROUTED, baseline_layout_id)
