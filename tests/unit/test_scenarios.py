from __future__ import annotations

from pathlib import Path

import pytest

from flowforge.core.config import OptimizationConfig, SlpConfig, load_optimization_config
from flowforge.core.schemas import FlowForgeDataset
from flowforge.optimization.scenario_manager import ScenarioSet, run_scenarios

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def opt() -> OptimizationConfig:
    return load_optimization_config(ROOT / "configs" / "optimization.yaml")


@pytest.fixture(scope="module")
def sset(
    dataset_expanded: FlowForgeDataset, opt: OptimizationConfig, slp_config: SlpConfig
) -> ScenarioSet:
    return run_scenarios(dataset_expanded, opt, slp_config)


def test_four_scenarios_all_feasible(sset: ScenarioSet) -> None:
    assert [r.scenario_id for r in sset.results] == ["S0", "S1", "S2", "S3"]
    for r in sset.results:
        assert r.feasible, (r.scenario_id, r.breakdown.violations, r.geometry_issues)


def test_optimality_claims_are_honest(sset: ScenarioSet) -> None:
    assert sset.get("S0").solver.optimality_claim == "not_applicable"
    assert sset.get("S1").solver.optimality_claim == "local_optimum_only"
    for sid in ("S2", "S3"):
        s = sset.get(sid).solver
        assert s.status == "OPTIMAL"
        assert s.optimality_claim == "proven_optimal_scaled_model"
        assert s.verified_by_enumeration is True
        assert s.gap == 0.0


def test_regression_pins_ff_slp_002(sset: ScenarioSet) -> None:
    s0, s1, s2, s3 = (sset.get(s) for s in ("S0", "S1", "S2", "S3"))
    assert s0.breakdown.z_total == pytest.approx(1.4560, abs=5e-4)
    assert s1.assignment == s0.assignment  # CRAFT is stuck at the baseline (documented finding)
    assert s2.breakdown.z_total == pytest.approx(1.2288, abs=5e-4)
    assert s2.breakdown.relocated_departments == ("D05", "D08", "D09")
    assert s3.breakdown.z_total == pytest.approx(1.5195, abs=5e-4)
    assert s3.breakdown.relocated_departments == ("D05", "D09")
    assert s2.breakdown.z_total <= s0.breakdown.z_total
    assert s2.breakdown.z_total <= s3.breakdown.z_total


def test_s3_is_a_real_alternative(sset: ScenarioSet, opt: OptimizationConfig) -> None:
    moved = sset.get("S3").breakdown.relocated_departments
    assert 1 <= len(moved) <= opt.low_disruption_max_relocations


def test_experiment_records_reproducible(
    dataset_expanded: FlowForgeDataset,
    opt: OptimizationConfig,
    slp_config: SlpConfig,
    sset: ScenarioSet,
) -> None:
    again = run_scenarios(dataset_expanded, opt, slp_config)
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
    assert {"L-S0", "L-S1", "L-S2", "L-S3"} <= ids
    keys = [(a.layout_id, a.department_id) for a in ds.layouts]
    assert len(keys) == len(set(keys))


def test_input_dataset_not_modified(
    dataset_expanded: FlowForgeDataset, opt: OptimizationConfig, slp_config: SlpConfig
) -> None:
    before = dataset_expanded.model_dump_json()
    run_scenarios(dataset_expanded, opt, slp_config, verify=False)
    assert dataset_expanded.model_dump_json() == before


def test_run_optimization_script(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "run_optimization", ROOT / "scripts" / "run_optimization.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main(["--out", str(tmp_path)]) == 0
    for name in (
        "scenarios.csv",
        "layouts.csv",
        "experiments.json",
        "sensitivity.csv",
        "report.md",
    ):
        assert (tmp_path / name).stat().st_size > 0
    assert "synthetic" in (tmp_path / "report.md").read_text(encoding="utf-8").lower()
