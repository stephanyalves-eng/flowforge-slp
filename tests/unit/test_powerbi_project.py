"""The Power BI specification is consistent and the export carries the new columns."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from flowforge.analytics.study import load_study
from flowforge.reporting.export import build_star_schema

ROOT = Path(__file__).resolve().parents[2]
PBI = ROOT / "dashboards" / "powerbi"


def _load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(f"pbi_{name}", PBI / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_report_specification_is_consistent() -> None:
    mod = _load("check_report")
    problems = mod.check()
    assert not problems, problems


def test_generated_power_query_matches_spec() -> None:
    mod = _load("build_powerquery")
    files = mod.render_all()
    for name, text in files.items():
        assert (PBI / "powerquery" / name).read_text(encoding="utf-8") == text, name


def test_star_schema_has_financials_and_flow(study_dir: Path) -> None:
    tables = build_star_schema(load_study(study_dir))
    fin = tables["fact_financials"]
    assert {"scenario_id", "investment", "payback_years"} <= set(fin.columns)
    assert "flow" in tables["fact_flow_cost"].columns
    assert "relocated" in tables["fact_scenario_result"].columns
    assert isinstance(fin, pd.DataFrame)


def test_measures_do_not_use_a_measure_as_a_filter_shortcut() -> None:
    """`Column = [Measure]` as a CALCULATE filter is rejected by Power BI; use a VAR."""
    text = (PBI / "dax" / "measures.dax").read_text(encoding="utf-8")
    assert "= [Focus Scenario]" not in text.replace("= [Focus Scenario]\n", "")
    assert "MAX ( SimPaired[CI Excludes Zero] )" not in text
