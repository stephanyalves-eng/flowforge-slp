from __future__ import annotations

import itertools
import math

import pytest

from flowforge.core.config import SlpConfig
from flowforge.core.schemas import FlowForgeDataset
from flowforge.geometry.routing import RoutingNetwork
from flowforge.optimization.cpsat import solve_cpsat
from flowforge.optimization.craft import run_craft
from flowforge.optimization.exhaustive import iter_feasible, solve_exhaustive
from flowforge.optimization.objective import (
    CostModel,
    assignment_rows,
    build_cost_model,
    with_weights,
)


def ext_model(
    ds: FlowForgeDataset,
    slp: SlpConfig,
    beta: float = 1.0,
    gamma: float = 0.0,
    routing: RoutingNetwork | None = None,
) -> CostModel:
    """Model with the OPTIONAL REL/relocation extensions switched on (user-supplied values)."""
    return build_cost_model(
        ds,
        "L-S0",
        routing,
        beta=beta,
        gamma=gamma,
        rel_weights=slp.relationship_weights,
        relocation_cost_per_m2=150.0,
        horizon_days=240.0,
    )


@pytest.fixture()
def tiny_model(tiny_dataset: FlowForgeDataset, slp_config: SlpConfig) -> CostModel:
    return ext_model(tiny_dataset, slp_config)


# Hand calculation (tiny dataset, see conftest):
#   routed distances  d(SL01,SL02)=10  d(SL01,SL03)=2  d(SL02,SL03)=12
#   pair cost rates   D01-D02 = 50, D02-D03 = 50, D01-D03 = 10  currency/(m*day)
#   REL weights       D01-D02 = 16 (A), D02-D03 = 16 (A), D01-D03 = 0 (U)
#   baseline D01->SL01 D02->SL02 D03->SL03:
#       handling/day = 50*10 + 50*12 + 10*2 = 1120;  C0 = 240 * 1120 = 268800
#       P = 16*10 + 16*12 = 352;  Pn = (16+16) * mean(10, 2, 12) = 32 * 8 = 256
#       Z0 = 1 + 352/256 = 2.375
#   best layouts put D02 in SL01: D01/D03 in SL02/SL03 either way
#       handling/day = 720, P = 192  ->  Z = 720*240/268800 + 192/256 = 1.392857...
def test_baseline_objective_hand_calculated(tiny_model: CostModel) -> None:
    b = tiny_model.evaluate(tiny_model.baseline)
    assert b.feasible
    assert b.handling_cost_per_day == pytest.approx(1120.0)
    assert b.handling_cost_horizon == pytest.approx(268800.0)
    assert b.rel_score == pytest.approx(352.0)
    assert tiny_model.handling_norm == pytest.approx(268800.0)
    assert tiny_model.rel_norm == pytest.approx(256.0)
    assert b.z_handling == pytest.approx(1.0)
    assert b.z_rel == pytest.approx(1.375)
    assert b.z_total == pytest.approx(2.375)
    assert b.relocated_departments == ()


def test_exhaustive_hand_calculated_optimum(tiny_model: CostModel) -> None:
    ex = solve_exhaustive(tiny_model)
    assert ex.feasible_count == 6  # 3! permutations, no restrictions
    assert ex.breakdown is not None
    assert ex.breakdown.z_total == pytest.approx(720 * 240 / 268800 + 192 / 256)
    assert ex.breakdown.handling_cost_per_day == pytest.approx(720.0)
    assert ex.optimal_ties == 2  # D01/D03 in either order around D02 at SL01
    # deterministic tie-break: fewer relocations, then smallest slot tuple -> D01 SL02, D02 SL01
    assert ex.assignment == (1, 0, 2)


def test_relocation_cost_hand_calculated(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    m = ext_model(tiny_dataset, slp_config, gamma=1.0)
    b = m.evaluate((1, 0, 2))  # D01 and D02 move; each 90 m2 * 150 = 13500
    assert b.relocation_cost == pytest.approx(27000.0)
    assert b.relocated_departments == ("D01", "D02")
    assert b.z_relocation == pytest.approx(27000.0 / 268800.0)
    assert b.z_total == pytest.approx(720 * 240 / 268800 + 192 / 256 + 27000 / 268800)


def test_infeasible_assignments_report_violations(tiny_model: CostModel) -> None:
    dup = tiny_model.evaluate((0, 0, 2))
    assert not dup.feasible
    assert math.isinf(dup.z_total)
    assert "share a slot" in dup.violations[0]
    assert not tiny_model.evaluate((0, 1)).feasible  # wrong length


def test_hard_separation_and_not_allowed(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig, tiny_model: CostModel
) -> None:
    fixed = tuple(
        d.model_copy(update={"fixed": d.department_id == "D01"}) for d in tiny_dataset.departments
    )
    ds = tiny_dataset.model_copy(update={"departments": fixed})
    m = build_cost_model(ds, "L-S0")
    assert not m.allowed[0, 1]  # fixed D01 may only use its baseline slot
    assert not m.evaluate((1, 0, 2)).feasible
    assert len(list(iter_feasible(m))) == 2


def test_blocked_route_makes_pair_infeasible(tiny_model: CostModel) -> None:
    from dataclasses import replace

    import numpy as np

    d = np.array(tiny_model.distance_m)
    d[0, 1] = d[1, 0] = math.inf  # no route SL01 <-> SL02, yet D01-D02 carry flow
    blocked = replace(tiny_model, distance_m=d)
    assert not blocked.evaluate(blocked.baseline).feasible
    assert any("no route" in v for v in blocked.violations(blocked.baseline))
    # the unreachable slot pair can only host departments that carry no flow or REL weight
    assert all(a[0] != 0 or a[1] != 1 for a in iter_feasible(blocked))


def test_assignment_rows(tiny_model: CostModel) -> None:
    rows = assignment_rows(tiny_model, (1, 0, 2), "L-X", "SX")
    assert [(r.department_id, r.slot_id) for r in rows] == [
        ("D01", "SL02"),
        ("D02", "SL01"),
        ("D03", "SL03"),
    ]


# ------------------------------------------------------------------ CRAFT
def test_craft_finds_hand_calculated_optimum(tiny_model: CostModel) -> None:
    r = run_craft(tiny_model)
    assert r.assignment == (1, 0, 2)
    assert r.breakdown.z_total == pytest.approx(720 * 240 / 268800 + 192 / 256)
    assert r.stop_reason == "local_optimum"
    assert [s.move for s in r.history] == ["swap D01<->D02"]
    assert r.history[0].z_before == pytest.approx(2.375)


def test_craft_accepts_only_improvements(
    dataset_expanded: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    m = build_cost_model(dataset_expanded, "L-S0")
    r = run_craft(m)
    zs = [r.history[0].z_before, *(s.z_after for s in r.history)] if r.history else []
    assert all(b < a for a, b in itertools.pairwise(zs))
    assert r.breakdown.feasible
    assert r.breakdown.z_total <= m.evaluate(m.baseline).z_total


def test_craft_rejects_infeasible_start(tiny_model: CostModel) -> None:
    with pytest.raises(ValueError, match="infeasible"):
        run_craft(tiny_model, start=(0, 0, 1))


def test_craft_respects_iteration_cap(tiny_model: CostModel) -> None:
    # cap of 1 still allows the single improving swap, then reports local optimum or cap
    r = run_craft(tiny_model, max_iterations=1)
    assert r.iterations <= 1


# ------------------------------------------------------------------ CP-SAT
def test_cpsat_matches_exhaustive_on_tiny(tiny_model: CostModel) -> None:
    cs = solve_cpsat(tiny_model, seed=3)
    ex = solve_exhaustive(tiny_model)
    assert cs.status == "OPTIMAL"
    assert cs.proven_optimal_scaled_model
    assert cs.assignment == ex.assignment == (1, 0, 2)
    assert cs.breakdown is not None and ex.breakdown is not None
    assert cs.breakdown.z_total == pytest.approx(ex.breakdown.z_total, abs=cs.rounding_error_bound)
    assert cs.gap == 0.0
    assert cs.best_bound == pytest.approx(cs.solver_objective, abs=1e-9)
    assert cs.tie_broken


def test_cpsat_relocation_bounds(tiny_model: CostModel) -> None:
    none = solve_cpsat(tiny_model, max_relocations=0)
    assert none.assignment == tiny_model.baseline
    all_move = solve_cpsat(tiny_model, min_relocations=3)
    assert all_move.assignment is not None
    assert len(tiny_model.relocations(all_move.assignment)) == 3
    assert solve_cpsat(tiny_model, min_relocations=2, max_relocations=1).status == "INFEASIBLE"


def test_cpsat_infeasible_model(tiny_model: CostModel) -> None:
    from dataclasses import replace

    import numpy as np

    allowed = np.array(tiny_model.allowed)
    allowed[0, :] = False
    broken = replace(tiny_model, allowed=allowed)
    r = solve_cpsat(broken)
    assert r.status == "INFEASIBLE"
    assert r.assignment is None
    assert not r.proven_optimal_scaled_model


def test_cpsat_deterministic(tiny_model: CostModel) -> None:
    runs = [solve_cpsat(tiny_model, seed=7).assignment for _ in range(3)]
    assert runs[0] == runs[1] == runs[2]


def test_weights_change_the_optimum(tiny_model: CostModel) -> None:
    only_rel = with_weights(tiny_model, 0.0, 1.0, 0.0)
    only_handling = with_weights(tiny_model, 1.0, 0.0, 0.0)
    assert solve_exhaustive(only_rel).breakdown is not None
    cs = solve_cpsat(only_handling)
    assert cs.assignment == solve_exhaustive(only_handling).assignment


def test_routing_is_used_for_dataset_models(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    net = RoutingNetwork(tiny_dataset.plant, tiny_dataset.slots)
    m = build_cost_model(tiny_dataset, "L-S0", net)
    assert m.distance_m[0, 2] == pytest.approx(2.0)  # routed, not the 11 m centroid distance


def test_default_model_is_data_only(tiny_dataset: FlowForgeDataset) -> None:
    m = build_cost_model(tiny_dataset, "L-S0")
    assert (m.alpha, m.beta, m.gamma) == (1.0, 0.0, 0.0)
    assert not m.rel_weight.any() and not m.relocation_cost.any()
    base = m.evaluate(m.baseline)
    assert base.handling_cost_per_day == pytest.approx(1120.0)  # hand calculation above
    assert base.z_total == pytest.approx(1.0)  # baseline is the reference
    best = solve_exhaustive(m)
    assert best.breakdown is not None
    assert best.breakdown.handling_cost_per_day == pytest.approx(720.0)
    assert best.breakdown.z_total == pytest.approx(720.0 / 1120.0)


def test_rel_term_requires_user_supplied_weights(tiny_dataset: FlowForgeDataset) -> None:
    with pytest.raises(ValueError, match="rel_weights"):
        build_cost_model(tiny_dataset, "L-S0", beta=1.0)


def test_craft_runs_to_local_optimum_without_cap(tiny_dataset: FlowForgeDataset) -> None:
    m = build_cost_model(tiny_dataset, "L-S0")
    free = run_craft(m)
    assert free.stop_reason == "local_optimum"
    capped = run_craft(m, max_iterations=0)
    assert capped.stop_reason == "max_iterations" and capped.assignment == m.baseline
