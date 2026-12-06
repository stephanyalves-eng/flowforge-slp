from __future__ import annotations

import numpy as np
import pytest
from pydantic import ValidationError

from flowforge.core.config import FlowClosenessThresholds, SlpConfig
from flowforge.core.schemas import Closeness, FlowForgeDataset, RelationshipSource
from flowforge.slp.from_to import build_from_to
from flowforge.slp.relationships import (
    DiscrepancyKind,
    compare_relationships,
    derive_flow_relationships,
    flow_closeness,
    hard_constraints,
    mark_reviewed,
    pending_review,
    rel_weight_matrix,
)

THR = FlowClosenessThresholds(a_ratio=0.6, e_ratio=0.3, i_ratio=0.1)


@pytest.mark.parametrize(
    ("ratio", "expected"),
    [
        (1.0, Closeness.A),
        (0.6, Closeness.A),
        (0.5999, Closeness.E),
        (0.3, Closeness.E),
        (0.2, Closeness.I),
        (0.1, Closeness.I),
        (0.0999, Closeness.O),
        (1e-9, Closeness.O),
        (0.0, Closeness.U),
    ],
)
def test_flow_closeness_boundaries(ratio: float, expected: Closeness) -> None:
    assert flow_closeness(ratio, THR) is expected


def test_thresholds_must_be_ordered() -> None:
    with pytest.raises(ValidationError):
        FlowClosenessThresholds(a_ratio=0.3, e_ratio=0.6, i_ratio=0.1)


def test_derived_relationships_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    ft = build_from_to(tiny_dataset)
    derived = {(r.department_a, r.department_b): r for r in derive_flow_relationships(ft, THR)}
    # symmetric flows: D01-D02 = 100, D02-D03 = 100, D01-D03 = 40; max = 100 -> 1.0, 1.0, 0.4
    assert derived[("D01", "D02")].closeness is Closeness.A
    assert derived[("D02", "D03")].closeness is Closeness.A
    assert derived[("D01", "D03")].closeness is Closeness.E
    assert all(r.source is RelationshipSource.FLOW_DERIVED for r in derived.values())
    assert all(not r.reviewed for r in derived.values())
    assert all(r.closeness is not Closeness.X for r in derived.values())


def test_no_flow_gives_u(tiny_dataset: FlowForgeDataset) -> None:
    ft = build_from_to(tiny_dataset, product_ids=[])
    assert {r.closeness for r in derive_flow_relationships(ft, THR)} == {Closeness.U}


def test_compare_flags_only_large_gaps_and_does_not_mutate(
    tiny_dataset: FlowForgeDataset,
) -> None:
    ft = build_from_to(tiny_dataset)
    derived = derive_flow_relationships(ft, THR)
    before = tuple(tiny_dataset.relationships)
    found = compare_relationships(tiny_dataset.relationships, derived, ft, min_level_gap=2)
    # D01-D03: judgment U (0) vs flow-derived E (3): gap +3 -> flagged; others agree
    assert [(d.department_a, d.department_b, d.level_gap) for d in found] == [("D01", "D03", 3)]
    assert found[0].kind is DiscrepancyKind.FLOW_EXCEEDS_JUDGMENT
    assert found[0].flow_units_per_day == 40
    assert tiny_dataset.relationships == before
    # a stricter gap threshold hides it
    assert compare_relationships(tiny_dataset.relationships, derived, ft, min_level_gap=4) == ()


def test_compare_flags_x_pair_with_flow(tiny_dataset: FlowForgeDataset) -> None:
    ft = build_from_to(tiny_dataset)
    rels = tuple(
        r.model_copy(update={"closeness": Closeness.X}) if r.department_b == "D03" else r
        for r in tiny_dataset.relationships
    )
    found = compare_relationships(rels, derive_flow_relationships(ft, THR), ft)
    assert {d.kind for d in found} == {DiscrepancyKind.X_WITH_FLOW}


def test_judgment_exceeding_flow(tiny_dataset: FlowForgeDataset) -> None:
    ft = build_from_to(tiny_dataset, product_ids=["P2"])  # only D01->D03 flows
    found = compare_relationships(
        tiny_dataset.relationships, derive_flow_relationships(ft, THR), ft, 2
    )
    kinds = {(d.department_a, d.department_b): d.kind for d in found}
    assert kinds[("D01", "D02")] is DiscrepancyKind.JUDGMENT_EXCEEDS_FLOW


def test_review_helpers(tiny_dataset: FlowForgeDataset) -> None:
    pending = pending_review(tiny_dataset.relationships)
    assert len(pending) == 3
    reviewed = mark_reviewed(pending[0])
    assert reviewed.reviewed and not pending[0].reviewed
    assert len(pending_review((reviewed, *pending[1:]))) == 2


def test_hard_constraints_from_generated_dataset(dataset: FlowForgeDataset) -> None:
    hard = hard_constraints(dataset.relationships)
    assert [(h.department_a, h.department_b, h.min_separation_m) for h in hard] == [
        ("D05", "D09", 15.0)
    ]


def test_rel_weight_matrix(tiny_dataset: FlowForgeDataset, slp_config: SlpConfig) -> None:
    m = rel_weight_matrix(
        tiny_dataset.relationships, slp_config.relationship_weights, ("D01", "D02", "D03")
    )
    expected = np.array([[0, 16, 0], [16, 0, 16], [0, 16, 0]], dtype=float)
    np.testing.assert_allclose(m, expected)


def test_slp_config_requires_all_weights(slp_config: SlpConfig) -> None:
    weights = {k: v for k, v in slp_config.relationship_weights.items() if k is not Closeness.X}
    with pytest.raises(ValidationError):
        slp_config.model_copy(update={"relationship_weights": weights}).model_validate(
            slp_config.model_copy(update={"relationship_weights": weights}).model_dump()
        )
