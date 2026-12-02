from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from flowforge.core.schemas import FlowForgeDataset
from flowforge.data.export import export_dataset
from flowforge.data.ingestion import load_dataset, verify_manifest


def test_roundtrip_is_lossless(dataset: FlowForgeDataset, tmp_path: Path) -> None:
    export_dataset(dataset, tmp_path)
    assert verify_manifest(tmp_path) == []
    assert load_dataset(tmp_path) == dataset


def test_export_is_byte_reproducible(dataset: FlowForgeDataset, tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    export_dataset(dataset, a)
    export_dataset(dataset, b)
    assert (a / "manifest.json").read_bytes() == (b / "manifest.json").read_bytes()


def test_tamper_detected(dataset: FlowForgeDataset, tmp_path: Path) -> None:
    export_dataset(dataset, tmp_path)
    with (tmp_path / "products.csv").open("a", encoding="utf-8") as fh:
        fh.write("x\n")
    assert verify_manifest(tmp_path)
    with pytest.raises(ValueError, match="manifest"):
        load_dataset(tmp_path)


def test_duckdb_can_query_parquet(dataset: FlowForgeDataset, tmp_path: Path) -> None:
    export_dataset(dataset, tmp_path)
    path = (tmp_path / "departments.parquet").as_posix()
    rows = duckdb.sql(f"select sum(area_m2) from '{path}'").fetchall()
    assert rows[0][0] == pytest.approx(2240.0)
