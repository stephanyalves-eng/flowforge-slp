from __future__ import annotations

import numpy as np
import pytest

from flowforge.core.schemas import FlowForgeDataset
from flowforge.slp.from_to import (
    build_from_to,
    dominant_flows,
    product_process_matrix,
    product_quantity_analysis,
)


def test_tiny_dataset_is_valid(tiny_dataset: FlowForgeDataset) -> None:
    assert validate_dataset_ok(tiny_dataset)


def validate_dataset_ok(ds: FlowForgeDataset) -> bool:
    from flowforge.core.validation import validate_dataset
    from flowforge.geometry.constraints import validate_geometry

    return validate_dataset(ds).ok and validate_geometry(ds, "L-S0").ok


def test_from_to_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    ft = build_from_to(tiny_dataset)
    assert ft.department_ids == ("D01", "D02", "D03")
    expected_units = np.array([[0, 100, 40], [0, 0, 100], [0, 0, 0]], dtype=float)
    expected_trips = np.array([[0, 10, 2], [0, 0, 10], [0, 0, 0]], dtype=float)
    # cost rate = units/day * cost per unit*m: 100*0.5, 40*0.25, 100*0.5
    expected_cost = np.array([[0, 50, 10], [0, 0, 50], [0, 0, 0]], dtype=float)
    np.testing.assert_allclose(ft.units_per_day, expected_units)
    np.testing.assert_allclose(ft.trips_per_day, expected_trips)
    np.testing.assert_allclose(ft.handling_cost_per_m_day, expected_cost)
    assert ft.units("D01", "D02") == 100
    assert ft.units("D02", "D01") == 0  # directed
    assert ft.total_units_per_day == 240
    sym = ft.symmetric_units_per_day()
    np.testing.assert_allclose(sym, sym.T)
    assert sym[0, 2] == 40
    assert ft.to_frame().loc["D01", "D03"] == 40


def test_from_to_product_filter(tiny_dataset: FlowForgeDataset) -> None:
    ft = build_from_to(tiny_dataset, ["P2"])
    assert ft.total_units_per_day == 40
    assert ft.units("D01", "D03") == 40


def test_from_to_is_read_only(tiny_dataset: FlowForgeDataset) -> None:
    ft = build_from_to(tiny_dataset)
    with pytest.raises(ValueError):
        ft.units_per_day[0, 1] = 1.0


def test_to_frame_rejects_unknown_kind(tiny_dataset: FlowForgeDataset) -> None:
    with pytest.raises(ValueError):
        build_from_to(tiny_dataset).to_frame("nope")


def test_dominant_flows_cover_share_deterministically(tiny_dataset: FlowForgeDataset) -> None:
    ft = build_from_to(tiny_dataset)
    top = dominant_flows(ft, 0.8)
    # shares: 100/240 = .4167 (D01->D02), 100/240 (D02->D03), 40/240; tie broken by ids
    assert [(f.from_id, f.to_id) for f in top] == [("D01", "D02"), ("D02", "D03")]
    assert top[-1].cumulative_share == pytest.approx(200 / 240)
    assert len(dominant_flows(ft, 1.0)) == 3


def test_product_quantity_analysis(tiny_dataset: FlowForgeDataset) -> None:
    pq = product_quantity_analysis(tiny_dataset)
    assert list(pq["product_id"]) == ["P1", "P2"]
    assert pq["share"].tolist() == pytest.approx([100 / 140, 40 / 140])
    # class uses the cumulative share *before* the product: P2 starts at 100/140 = 71% < 80% -> A
    assert list(pq["abc_class"]) == ["A", "A"]
    pq2 = product_quantity_analysis(tiny_dataset, abc_shares=(0.5, 0.9))
    assert list(pq2["abc_class"]) == ["A", "B"]  # P2 starts at 71%: >= 50% and < 90%


def test_product_process_matrix(tiny_dataset: FlowForgeDataset) -> None:
    m = product_process_matrix(tiny_dataset)
    assert m.loc["P1"].tolist() == [1, 1, 1]
    assert m.loc["P2"].tolist() == [1, 0, 1]
