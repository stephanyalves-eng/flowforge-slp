from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from flowforge.analytics.kpis import (
    KPI_DEFINITIONS,
    kpi_definitions_frame,
    paired_vs_reference,
    scenario_kpi_table,
    simulated_kpis,
)
from flowforge.analytics.store import CANNED_QUERIES, check_select, connect, run_select
from flowforge.analytics.study import META_NAME, TABLES, Study, load_study
from flowforge.reporting.export import (
    build_star_schema,
    check_star_schema,
    export_powerbi,
    study_tables_zip,
    zip_directory,
)
from flowforge.reporting.report import DISCLAIMER, build_report

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def study(study_dir: Path, dataset_dir: Path) -> Study:
    return load_study(study_dir, dataset_dir)


def test_study_round_trip(study: Study, study_dir: Path) -> None:
    assert set(TABLES) <= set(study.tables)
    for name in TABLES:
        assert (study_dir / f"{name}.parquet").exists() and (study_dir / f"{name}.csv").exists()
    assert study.selected_scenario == "S3-K3"
    assert study.scenario_ids[:3] == ("S0", "S1", "S2")
    assert study.layout_of("S3-K3") == "L-S3-K3"
    assert {a.layout_id for a in study.dataset.layouts} >= {"L-S0", "L-S2", "L-S3-K3"}


def test_load_study_errors(study_dir: Path, dataset_dir: Path, tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_study(tmp_path, dataset_dir)
    meta = json.loads((study_dir / META_NAME).read_text(encoding="utf-8"))
    bad = tmp_path / "bad"
    shutil.copytree(study_dir, bad)
    meta["dataset_config_hash"] = "0" * 64
    (bad / META_NAME).write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        load_study(bad, dataset_dir)
    (bad / "scenarios.parquet").unlink()
    with pytest.raises(FileNotFoundError, match="scenarios"):
        load_study(bad, dataset_dir)


def test_kpi_tables(study: Study) -> None:
    defs = kpi_definitions_frame()
    assert len(defs) == len(KPI_DEFINITIONS) and defs["kpi_id"].is_unique
    sim = simulated_kpis(study)
    assert set(sim["scenario_id"]) == set(study.scenario_ids)
    table = scenario_kpi_table(study, ["S0", "S3-K3"])
    assert list(table["scenario_id"]) == ["S0", "S3-K3"]
    paired = paired_vs_reference(study, "S0", ["S3-K3"])
    assert not paired.empty and set(paired["scenario_id"]) == {"S3-K3"}


def test_check_select_accepts_and_rejects() -> None:
    assert check_select("select 1;") == "select 1"
    assert check_select("WITH a AS (SELECT 1) SELECT * FROM a").startswith("WITH")
    for bad in (
        "",
        "DROP TABLE scenarios",
        "select 1; select 2",
        "delete from scenarios",
        "select * from read_csv('x.csv')",
        "copy scenarios to 'x.csv'",
        "attach 'a.db'",
    ):
        with pytest.raises(ValueError):
            check_select(bad)


def test_canned_queries_run(study: Study) -> None:
    con = connect(study)
    for name, sql in CANNED_QUERIES.items():
        df = run_select(con, sql)
        assert isinstance(df, pd.DataFrame), name
    assert len(run_select(con, "SELECT * FROM scenarios", limit=2)) == 2


def test_duckdb_cannot_read_files(study: Study, tmp_path: Path) -> None:
    f = tmp_path / "x.csv"
    f.write_text("a\n1\n", encoding="utf-8")
    con = connect(study)
    with pytest.raises(Exception):  # noqa: B017 - any duckdb permission/parser error is fine
        con.execute(f"SELECT * FROM '{f.as_posix()}'").fetchall()


def test_star_schema_is_sound_and_checks_detect_breakage(study: Study) -> None:
    tables = build_star_schema(study)
    assert check_star_schema(tables) == []
    broken = {k: v.copy() for k, v in tables.items()}
    fact = next(n for n in broken if n.startswith("fact_"))
    dup = pd.concat([broken[fact], broken[fact].head(1)], ignore_index=True)
    assert any("duplicate" in p for p in check_star_schema({**broken, fact: dup}))
    assert any("missing table" in p for p in check_star_schema({}))


def test_export_powerbi_manifest(study: Study, tmp_path: Path) -> None:
    manifest = export_powerbi(study, tmp_path / "pbi")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["is_synthetic"] is True
    import hashlib

    for name, info in data["files"].items():
        got = hashlib.sha256((manifest.parent / name).read_bytes()).hexdigest()
        assert got == info["sha256"], name
    assert (manifest.parent / "data_dictionary.csv").exists()
    assert any(p.suffix == ".parquet" for p in manifest.parent.iterdir())


def test_zip_helpers(study: Study, tmp_path: Path) -> None:
    manifest = export_powerbi(study, tmp_path / "pbi")
    data = zip_directory(manifest.parent)
    import io

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert "manifest.json" in zf.namelist()
    with zipfile.ZipFile(io.BytesIO(study_tables_zip(study))) as zf:
        assert any(n.endswith(".csv") for n in zf.namelist())


def test_report_has_disclaimer_and_all_scenarios(study: Study) -> None:
    text = build_report(study)
    assert DISCLAIMER in text
    for sid in study.scenario_ids:
        assert sid in text


def test_study_carries_its_own_dataset(study_dir: Path) -> None:
    assert (study_dir / "dataset" / "manifest.json").exists()
    own = load_study(study_dir)  # no dataset path: read from the study folder
    assert own.selected_scenario == "S3-K3"
