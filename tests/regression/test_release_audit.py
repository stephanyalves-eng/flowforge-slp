"""Release audit: independent recomputation and reconciliation of reported figures.

These tests recompute numbers from the dataset or the raw tables instead of reading the value under
test, so a wrong formula in the reporting layer cannot hide behind itself.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd
import pytest

from flowforge.analytics.study import Study, load_study
from flowforge.reporting.export import build_star_schema, check_star_schema

ROOT = Path(__file__).resolve().parents[2]
COMMITTED_EXPORT = ROOT / "dashboards" / "exports" / "ff-slp-002"


@pytest.fixture(scope="module")
def study(study_dir: Path) -> Study:
    return load_study(study_dir)


def test_flow_costs_reconcile_with_scenario_totals(study: Study) -> None:
    tables = build_star_schema(study)
    by_scenario = tables["fact_flow_cost"].groupby("scenario_id")["handling_cost_per_day"].sum()
    result = tables["fact_scenario_result"].set_index("scenario_id")["handling_cost_per_day"]
    for scenario, total in by_scenario.items():
        assert math.isclose(total, result[scenario], rel_tol=1e-9), scenario


def test_star_schema_has_no_integrity_problems(study: Study) -> None:
    assert check_star_schema(build_star_schema(study)) == []


def test_financials_recomputed_from_the_dataset(study: Study) -> None:
    """Investment and payback from raw department prices, not from the financials module."""
    ds = study.dataset
    price = {d.department_id: d.relocation_cost for d in ds.departments}
    project = ds.plant.relocation_project_cost
    days = ds.plant.working_days_per_month * 12
    results = build_star_schema(study)["fact_scenario_result"].set_index("scenario_id")
    fin = build_star_schema(study)["fact_financials"].set_index("scenario_id")
    for scenario, row in results.iterrows():
        moved = str(row["relocated"]).split() if isinstance(row["relocated"], str) else []
        expected = sum(price[d] for d in moved) + (project if moved else 0.0)
        assert fin.loc[scenario, "investment"] == pytest.approx(expected)
        saving_year = row["saving_per_day"] * days
        assert fin.loc[scenario, "saving_per_year"] == pytest.approx(saving_year)
        if moved and saving_year > 0:
            assert fin.loc[scenario, "payback_years"] == pytest.approx(expected / saving_year)


def test_saving_is_baseline_minus_scenario_cost(study: Study) -> None:
    res = build_star_schema(study)["fact_scenario_result"].set_index("scenario_id")
    base = res.loc["S0", "handling_cost_per_day"]
    for _, row in res.iterrows():
        assert row["saving_per_day"] == pytest.approx(base - row["handling_cost_per_day"])
        assert row["relative_to_baseline"] == pytest.approx(row["handling_cost_per_day"] / base)


def test_simulation_replications_have_no_impossible_states(study: Study) -> None:
    reps = build_star_schema(study)["fact_simulation_replication"]
    assert reps["value"].map(math.isfinite).all()
    nonneg = reps["metric"].str.contains(
        "time|throughput|wip|distance|share|batches|cycle|downtime", regex=True
    )
    assert (reps.loc[nonneg, "value"] >= -1e-9).all()
    shares = reps["metric"].str.contains("share|utilization", regex=True)
    # a share of time cannot exceed 1; utilization of a pool is busy time over capacity time
    assert (reps.loc[shares, "value"] <= 1.0 + 1e-9).all()


def test_every_replication_has_one_value_per_metric(study: Study) -> None:
    reps = build_star_schema(study)["fact_simulation_replication"]
    counts = reps.groupby(["scenario_id", "replication", "metric"]).size()
    assert (counts == 1).all()
    seeds = reps.groupby(["scenario_id", "replication"])["seed"].nunique()
    assert (seeds == 1).all()


def test_committed_power_bi_export_matches_its_manifest() -> None:
    manifest = json.loads((COMMITTED_EXPORT / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["is_synthetic"] is True
    for name, meta in manifest["files"].items():
        data = (COMMITTED_EXPORT / name).read_bytes()
        assert len(data) == meta["bytes"], name
        assert hashlib.sha256(data).hexdigest() == meta["sha256"], name


def test_committed_export_reconciles_with_its_own_tables() -> None:
    res = pd.read_csv(COMMITTED_EXPORT / "fact_scenario_result.csv").set_index("scenario_id")
    flows = pd.read_csv(COMMITTED_EXPORT / "fact_flow_cost.csv")
    by_scenario = flows.groupby("scenario_id")["handling_cost_per_day"].sum()
    for scenario, total in by_scenario.items():
        assert total == pytest.approx(res.loc[scenario, "handling_cost_per_day"], rel=1e-6)


def test_transit_time_separates_layouts_that_lead_time_does_not(study: Study) -> None:
    """F7: transit time follows routed distance, lead time is dominated by queueing."""
    summary = study.tables["simulation_summary"]
    transit = summary[summary["metric"] == "transit_time_h_mean"].set_index("scenario_id")["mean"]
    lead = summary[summary["metric"] == "lead_time_h_mean"].set_index("scenario_id")["mean"]
    assert (transit > 0).all()
    assert (transit < lead).all()
    assert transit["S2"] < transit["S0"]
    assert transit["S3-K3"] < transit["S0"]
    assert (transit / lead).max() < 0.02  # transit is a small share of the lead time
