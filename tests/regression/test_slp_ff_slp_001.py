"""Pins of SLP structural facts for FF-SLP-001 (seed 20261122). These record what the code
computes from the synthetic data today; they are not engineering results or targets."""

from __future__ import annotations

import pytest

from flowforge.core.config import SlpConfig
from flowforge.core.schemas import FlowForgeDataset
from flowforge.slp.from_to import build_from_to, product_process_matrix
from flowforge.slp.relationships import compare_relationships, derive_flow_relationships
from flowforge.slp.space_requirements import analyze_space


def test_assignment_freedom_is_very_small(dataset: FlowForgeDataset) -> None:
    """Quantifies limitation #4: the slot set leaves few alternatives to optimize over."""
    sp = analyze_space(dataset, "L-S0")
    assert sp.feasible_assignment_count == 4
    assert not sp.count_truncated
    assert sp.utilization == pytest.approx(2240 / 2280)


def test_compatible_slot_counts(dataset: FlowForgeDataset) -> None:
    sp = analyze_space(dataset, "L-S0")
    counts = {d.department_id: len(d.compatible_slot_ids) for d in sp.departments}
    assert counts == {
        "D01": 1,
        "D02": 3,
        "D03": 5,
        "D04": 3,
        "D05": 8,
        "D06": 1,
        "D07": 10,
        "D08": 10,
        "D09": 4,
        "D10": 1,
    }


def test_flow_conservation_total(dataset: FlowForgeDataset) -> None:
    ft = build_from_to(dataset)
    matrix = product_process_matrix(dataset)
    demand = {p.product_id: p.demand_per_day for p in dataset.products}
    expected = sum(demand[pid] * (matrix.loc[pid].sum() - 1) for pid in matrix.index)
    assert ft.total_units_per_day == pytest.approx(expected)


def test_review_items_on_baseline(dataset: FlowForgeDataset, slp_config: SlpConfig) -> None:
    ft = build_from_to(dataset)
    found = compare_relationships(
        dataset.relationships,
        derive_flow_relationships(ft, slp_config.flow_thresholds),
        ft,
        slp_config.discrepancy_min_level_gap,
    )
    assert {(d.department_a, d.department_b) for d in found} == {("D03", "D05"), ("D03", "D06")}
