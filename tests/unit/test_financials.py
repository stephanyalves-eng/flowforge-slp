from __future__ import annotations

import math

import pandas as pd
import pytest

from flowforge.analytics.financials import financials_table
from flowforge.core.schemas import FlowForgeDataset


def _scen(rows: list[tuple[str, str, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"scenario_id": s, "relocated": r, "saving_per_day": v} for s, r, v in rows]
    )


def test_hand_calculated_investment_and_payback(dataset_expanded: FlowForgeDataset) -> None:
    fin = financials_table(
        dataset_expanded, _scen([("S0", "", 0.0), ("S3-K3", "D05 D08 D09", 240.0)])
    ).set_index("scenario_id")
    # D05 180 m2 x 450 + D08 160 x 90 + D09 240 x 60 = 81000 + 14400 + 14400; project 25000
    assert fin.loc["S3-K3", "department_cost"] == pytest.approx(109_800.0)
    assert fin.loc["S3-K3", "investment"] == pytest.approx(134_800.0)
    assert fin.loc["S3-K3", "saving_per_year"] == pytest.approx(240.0 * 20 * 12)
    assert fin.loc["S3-K3", "payback_years"] == pytest.approx(134_800.0 / (240.0 * 240))
    assert fin.loc["S0", "investment"] == 0.0 and fin.loc["S0", "payback_years"] == 0.0


def test_no_saving_means_undefined_payback(dataset_expanded: FlowForgeDataset) -> None:
    fin = financials_table(dataset_expanded, _scen([("X", "D05", -5.0)]))
    assert math.isnan(fin.loc[0, "payback_years"])


def test_dataset_without_prices_gives_empty_table(dataset_expanded: FlowForgeDataset) -> None:
    ds = dataset_expanded.model_copy(
        update={
            "plant": dataset_expanded.plant.model_copy(update={"relocation_project_cost": None})
        }
    )
    assert financials_table(ds, _scen([("S3-K3", "D05", 1.0)])).empty


def test_study_has_financials(study_dir) -> None:  # type: ignore[no-untyped-def]
    fin = pd.read_parquet(study_dir / "financials.parquet")
    assert len(fin) == 8 and (fin["investment"] >= 0).all()


def test_run_settings_roundtrip_and_folder(dataset_expanded: FlowForgeDataset) -> None:
    from pathlib import Path

    from flowforge.analytics.runs import RunSettings, run_folder
    from flowforge.core.config import load_optimization_config, load_simulation_config

    root = Path(__file__).resolve().parents[2]
    opt = load_optimization_config(root / "configs" / "optimization.yaml")
    sim = load_simulation_config(root / "configs" / "simulation.yaml")
    base = RunSettings.from_configs(opt, sim)
    o2, s2 = base.to_configs(opt, sim)
    assert o2 == opt and s2 == sim
    changed = base.model_copy(update={"replications": 5})
    assert changed.to_configs(opt, sim)[1].replications == 5
    a = run_folder(Path("x"), dataset_expanded, base)
    assert a == run_folder(Path("x"), dataset_expanded, base)
    assert a != run_folder(Path("x"), dataset_expanded, changed)
    with pytest.raises(ValueError):
        RunSettings(**{**base.model_dump(), "replications": 1})
