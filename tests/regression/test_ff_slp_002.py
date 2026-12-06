"""Pins for FF-SLP-002 (expanded plant). Structural facts, not performance results."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from flowforge.core.config import BandSpec, load_plant_config
from flowforge.core.schemas import FlowForgeDataset
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import validate_all
from flowforge.slp.space_requirements import analyze_space

ROOT = Path(__file__).resolve().parents[2]


def test_expanded_dataset_is_valid_and_larger(dataset_expanded: FlowForgeDataset) -> None:
    ds = dataset_expanded
    assert ds.provenance.dataset_id == "FF-SLP-002"
    assert ds.plant.area_m2 == pytest.approx(3200)
    assert sum(d.area_m2 for d in ds.departments) == pytest.approx(2240)  # departments unchanged
    assert len(ds.slots) == 12
    assert validate_all(ds).ok


def test_spare_slots_start_empty(dataset_expanded: FlowForgeDataset) -> None:
    used = {a.slot_id for a in dataset_expanded.layouts if a.layout_id == "L-S0"}
    spare = {s.slot_id for s in dataset_expanded.slots} - used
    assert len(spare) == 2
    assert len(used) == 10


def test_shipping_dock_touches_plant_edge(dataset_expanded: FlowForgeDataset) -> None:
    ds = dataset_expanded
    slot_of = {a.department_id: a.slot_id for a in ds.layouts}
    slots = {s.slot_id: s for s in ds.slots}
    assert slots[slot_of["D10"]].x_m + slots[slot_of["D10"]].width_m == pytest.approx(80.0)
    assert slots[slot_of["D01"]].x_m == pytest.approx(0.0)


def test_assignment_freedom_pinned(dataset_expanded: FlowForgeDataset) -> None:
    """Exact backtracking count (not truncated); FF-SLP-001 admits only 4."""
    sp = analyze_space(dataset_expanded, "L-S0")
    assert sp.feasible_assignment_count == 1992
    assert not sp.count_truncated
    assert sp.utilization == pytest.approx(2240 / 3040)


def test_same_departments_flows_and_rel_as_001(
    dataset: FlowForgeDataset, dataset_expanded: FlowForgeDataset
) -> None:
    assert dataset.departments == dataset_expanded.departments
    assert dataset.flows == dataset_expanded.flows
    assert dataset.relationships == dataset_expanded.relationships


def test_expanded_is_reproducible() -> None:
    cfg = load_plant_config(ROOT / "configs" / "plant_ff-slp-002.yaml")
    assert generate_dataset(cfg) == generate_dataset(cfg)


def test_band_rejects_out_of_range_spare() -> None:
    with pytest.raises(ValidationError, match="out of range"):
        BandSpec(
            band_id="b",
            y_m=0,
            height_m=10,
            access_y_m=10,
            department_order=("D01",),
            spare_slots=({"width_m": 5, "before_index": 2},),  # type: ignore[arg-type]
        )
