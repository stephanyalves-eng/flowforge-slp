"""Regression pins for structural facts of FF-SLP-001 (not performance results)."""

from __future__ import annotations

from flowforge.core.schemas import FlowForgeDataset


def test_baseline_layout_places_every_department_once(dataset: FlowForgeDataset) -> None:
    rows = [a for a in dataset.layouts if a.layout_id == "L-S0"]
    assert sorted(a.department_id for a in rows) == [f"D{i:02d}" for i in range(1, 11)]
    assert {a.scenario_id for a in rows} == {"S0"}


def test_slot_and_corridor_area_fit_in_plant(dataset: FlowForgeDataset) -> None:
    slot_area = sum(s.width_m * s.height_m for s in dataset.slots)
    corridor_area = sum(c.area_m2 for c in dataset.plant.corridors)
    assert slot_area + corridor_area <= dataset.plant.area_m2 + 1e-9


def test_blueprint_department_areas(dataset: FlowForgeDataset) -> None:
    areas = {d.department_id: d.area_m2 for d in dataset.departments}
    assert areas == {
        "D01": 180,
        "D02": 300,
        "D03": 220,
        "D04": 300,
        "D05": 180,
        "D06": 320,
        "D07": 160,
        "D08": 160,
        "D09": 240,
        "D10": 180,
    }
