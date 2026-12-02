from __future__ import annotations

from collections.abc import Iterable

import pytest

from flowforge.core.schemas import FlowForgeDataset, LayoutAssignment
from flowforge.core.validation import (
    DatasetValidationError,
    ValidationIssue,
    assert_valid,
    validate_dataset,
)
from flowforge.data.ingestion import validate_all
from flowforge.geometry.constraints import check_layout, check_slots


def codes(issues: Iterable[ValidationIssue]) -> set[str]:
    return {i.code for i in issues}


def swapped_layout(ds: FlowForgeDataset, layout_id: str, a: str, b: str) -> FlowForgeDataset:
    base = {x.department_id: x.slot_id for x in ds.layouts}
    base[a], base[b] = base[b], base[a]
    rows = tuple(
        LayoutAssignment(layout_id=layout_id, scenario_id="S9", department_id=d, slot_id=s)
        for d, s in base.items()
    )
    return ds.model_copy(update={"layouts": ds.layouts + rows})


def test_generated_dataset_is_fully_valid(dataset: FlowForgeDataset) -> None:
    report = validate_all(dataset)
    assert report.ok, report.errors
    assert not report.warnings
    assert_valid(report)


def test_duplicate_ids_detected(dataset: FlowForgeDataset) -> None:
    bad = dataset.model_copy(update={"products": (*dataset.products, dataset.products[0])})
    assert "DUPLICATE_ID" in codes(validate_dataset(bad).errors)


def test_unknown_reference_detected(dataset: FlowForgeDataset) -> None:
    flow = dataset.flows[0].model_copy(update={"to_id": "D99"})
    bad = dataset.model_copy(update={"flows": (flow, *dataset.flows[1:])})
    assert "UNKNOWN_REFERENCE" in codes(validate_dataset(bad).errors)


def test_flow_conservation_violation_detected(dataset: FlowForgeDataset) -> None:
    f0 = dataset.flows[0]
    flow = f0.model_copy(update={"trips_per_day": f0.trips_per_day * 2})
    bad = dataset.model_copy(update={"flows": (flow, *dataset.flows[1:])})
    assert "FLOW_CONSERVATION" in codes(validate_dataset(bad).errors)


def test_missing_flow_detected(dataset: FlowForgeDataset) -> None:
    bad = dataset.model_copy(update={"flows": dataset.flows[1:]})
    assert "FLOW_ROUTING_MISMATCH" in codes(validate_dataset(bad).errors)


def test_routing_gap_detected(dataset: FlowForgeDataset) -> None:
    routing = tuple(
        r for r in dataset.routing if not (r.product_id == "P01" and r.operation_sequence == 3)
    )
    bad = dataset.model_copy(update={"routing": routing})
    assert "ROUTING_SEQUENCE" in codes(validate_dataset(bad).errors)


def test_area_budget_exceeded_detected(dataset: FlowForgeDataset) -> None:
    small = dataset.plant.model_copy(update={"width_m": 30.0})
    bad = dataset.model_copy(update={"plant": small})
    assert "AREA_BUDGET" in codes(validate_dataset(bad).errors)


def test_overlapping_slots_detected(dataset: FlowForgeDataset) -> None:
    moved = dataset.slots[1].model_copy(update={"x_m": dataset.slots[0].x_m})
    slots = (dataset.slots[0], moved, *dataset.slots[2:])
    assert "SLOT_OVERLAP" in codes(check_slots(dataset.plant, slots))


def test_slot_outside_plant_detected(dataset: FlowForgeDataset) -> None:
    s = dataset.slots[0].model_copy(update={"x_m": 55.0, "access_x_m": 56.0})
    assert "SLOT_OUTSIDE_PLANT" in codes(check_slots(dataset.plant, (s,)))


def test_layout_with_shared_slot_detected(dataset: FlowForgeDataset) -> None:
    rows = list(dataset.layouts)
    rows[1] = LayoutAssignment(
        layout_id="L-S0",
        scenario_id="S0",
        department_id=rows[1].department_id,
        slot_id=rows[0].slot_id,
    )
    bad = dataset.model_copy(update={"layouts": tuple(rows)})
    assert "LAYOUT_SLOT_SHARED" in codes(check_layout(bad, "L-S0"))


def test_unknown_layout_reported(dataset: FlowForgeDataset) -> None:
    assert "LAYOUT_MISSING" in codes(check_layout(dataset, "L-NOPE"))


def test_dimension_misfit_detected(dataset: FlowForgeDataset) -> None:
    """D06 (16.75 m wide) swapped into D07's 8.5 m slot cannot fit."""
    bad = swapped_layout(dataset, "L-BAD", "D06", "D07")
    assert "LAYOUT_DOES_NOT_FIT" in codes(check_layout(bad, "L-BAD", "L-S0"))


def test_hard_separation_violation_detected(dataset: FlowForgeDataset) -> None:
    """Swapping D05 into D08's slot puts it right next to D09 (gap 0 m < 15 m required)."""
    bad = swapped_layout(dataset, "L-HARD", "D05", "D08")
    assert "LAYOUT_HARD_SEPARATION" in codes(check_layout(bad, "L-HARD", "L-S0"))


def test_fixed_department_moved_detected(dataset: FlowForgeDataset) -> None:
    bad = swapped_layout(dataset, "L-FIX", "D01", "D10")
    assert "LAYOUT_FIXED_MOVED" in codes(check_layout(bad, "L-FIX", "L-S0"))


def test_assert_valid_raises(dataset: FlowForgeDataset) -> None:
    bad = dataset.model_copy(update={"flows": dataset.flows[1:]})
    with pytest.raises(DatasetValidationError):
        assert_valid(validate_dataset(bad))
