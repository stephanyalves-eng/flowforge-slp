from __future__ import annotations

from pathlib import Path

import pytest

from flowforge.core.config import OptimizationConfig, load_optimization_config
from flowforge.core.schemas import FlowForgeDataset
from flowforge.optimization.scenario_manager import ScenarioSet, run_scenarios

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def opt() -> OptimizationConfig:
    return load_optimization_config(ROOT / "configs" / "optimization.yaml")


@pytest.fixture(scope="module")
def sset(dataset_expanded: FlowForgeDataset, opt: OptimizationConfig) -> ScenarioSet:
    return run_scenarios(dataset_expanded, opt)


def test_scenarios_present_and_feasible(sset: ScenarioSet) -> None:
    ids = [r.scenario_id for r in sset.results]
    assert ids[:3] == ["S0", "S1", "S2"]
    assert all(i.startswith("S3-K") for i in ids[3:]) and len(ids) > 3
    for r in sset.results:
        assert r.feasible, (r.scenario_id, r.breakdown.violations, r.geometry_issues)


def test_optimality_claims_are_honest(sset: ScenarioSet) -> None:
    assert sset.get("S0").solver.optimality_claim == "not_applicable"
    assert sset.get("S1").solver.optimality_claim == "local_optimum_only"
    for r in sset.results[2:]:
        s = r.solver
        assert s.status == "OPTIMAL"
        assert s.optimality_claim == "proven_optimal_scaled_model"
        assert s.verified_by_enumeration is True
        assert s.gap == 0.0


def test_regression_pins_ff_slp_002(sset: ScenarioSet) -> None:
    s0, s1, s2 = (sset.get(s) for s in ("S0", "S1", "S2"))
    assert s0.breakdown.z_total == pytest.approx(1.0)
    assert s0.breakdown.handling_cost_per_day == pytest.approx(707.81, abs=0.01)
    assert s2.breakdown.handling_cost_per_day == pytest.approx(368.09, abs=0.01)
    assert s2.breakdown.relocated_departments == ("D02", "D03", "D05", "D06", "D07", "D08", "D09")
    assert s1.breakdown.handling_cost_per_day == pytest.approx(566.76, abs=0.01)
    assert s1.solver.status == "LOCAL_OPTIMUM"
    assert s2.breakdown.z_total <= s1.breakdown.z_total <= s0.breakdown.z_total


def test_frontier_is_monotone_and_bounded_by_budget(sset: ScenarioSet) -> None:
    frontier = [sset.get("S0"), *sset.results[3:], sset.get("S2")]
    frontier.sort(key=lambda r: len(r.breakdown.relocated_departments))
    costs = [r.breakdown.handling_cost_per_day for r in frontier]
    moves = [len(r.breakdown.relocated_departments) for r in frontier]
    assert costs == sorted(costs, reverse=True)  # more relocations never cost more
    assert len(set(moves)) == len(moves)  # one layout per number of moves (no duplicates)
    for r in sset.results[3:]:
        budget = int(r.scenario_id.removeprefix("S3-K"))
        assert len(r.breakdown.relocated_departments) <= budget
    assert len({r.assignment for r in sset.results}) >= len(sset.results) - 1  # S1 may repeat none


def test_relocated_area_comes_from_departments(
    sset: ScenarioSet, dataset_expanded: FlowForgeDataset
) -> None:
    area = {d.department_id: d.area_m2 for d in dataset_expanded.departments}
    for r in sset.results:
        assert r.relocated_area_m2 == pytest.approx(
            sum(area[d] for d in r.breakdown.relocated_departments)
        )
    assert sset.get("S0").relocated_area_m2 == 0.0


def test_experiment_records_reproducible(
    dataset_expanded: FlowForgeDataset, opt: OptimizationConfig, sset: ScenarioSet
) -> None:
    again = run_scenarios(dataset_expanded, opt)
    for a, b in zip(sset.results, again.results, strict=True):
        assert a.assignment == b.assignment
        assert a.experiment.config_hash == b.experiment.config_hash
        assert a.experiment.created_at == dataset_expanded.provenance.generated_at
        assert a.experiment.seed_set == (opt.random_seed,)


def test_dataset_with_layouts_has_no_duplicates(
    sset: ScenarioSet, dataset_expanded: FlowForgeDataset
) -> None:
    ds = sset.dataset_with_layouts(dataset_expanded)
    ids = {a.layout_id for a in ds.layouts}
    assert {f"L-{r.scenario_id}" for r in sset.results} <= ids
    keys = [(a.layout_id, a.department_id) for a in ds.layouts]
    assert len(keys) == len(set(keys))


def test_input_dataset_not_modified(
    dataset_expanded: FlowForgeDataset, opt: OptimizationConfig
) -> None:
    before = dataset_expanded.model_dump_json()
    run_scenarios(dataset_expanded, opt, verify=False)
    assert dataset_expanded.model_dump_json() == before


def test_config_has_no_modelling_weights(opt: OptimizationConfig) -> None:
    assert set(opt.model_dump()) == {
        "random_seed",
        "solver_time_limit_s",
        "cost_scale",
        "selected_relocation_budget",  # owner decision, not a model weight
    }


def test_run_optimization_script(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "run_optimization", ROOT / "scripts" / "run_optimization.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path)]) == 0
    for name in ("scenarios.csv", "layouts.csv", "experiments.json", "rel_diagnostic.csv"):
        assert (tmp_path / name).stat().st_size > 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "fictitious" in text and "no weights" in text


def test_selected_s3_is_the_largest_point_within_budget(sset: ScenarioSet) -> None:
    assert sset.selected_s3(None) is None
    ks = sorted(int(r.scenario_id.removeprefix("S3-K")) for r in sset.results[3:])
    pick = sset.selected_s3(ks[-1] + 5)
    assert pick is not None and pick.scenario_id == f"S3-K{ks[-1]}"
    low = sset.selected_s3(ks[0])
    assert low is not None and low.scenario_id == f"S3-K{ks[0]}"
    assert sset.selected_s3(0) is None


def test_committed_config_selects_k3() -> None:
    from pathlib import Path

    from flowforge.core.config import load_optimization_config

    cfg = load_optimization_config(
        Path(__file__).resolve().parents[2] / "configs" / "optimization.yaml"
    )
    assert cfg.selected_relocation_budget == 3
