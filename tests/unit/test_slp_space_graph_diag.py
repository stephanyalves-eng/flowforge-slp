from __future__ import annotations

import pytest

from flowforge.core.config import SlpConfig
from flowforge.core.schemas import Closeness, FlowForgeDataset, Relationship
from flowforge.slp.diagnostics import FindingLevel, diagnose_layout
from flowforge.slp.from_to import build_from_to
from flowforge.slp.relationship_graph import build_relationship_graph, strongest_edges
from flowforge.slp.relationships import derive_flow_relationships
from flowforge.slp.space_requirements import analyze_space, compatible_slots


def codes(report: object) -> set[str]:
    return {f.code for f in report.findings}  # type: ignore[attr-defined]


# ------------------------------------------------------------------ space
def test_space_tiny_hand_calculated(tiny_dataset: FlowForgeDataset) -> None:
    sp = analyze_space(tiny_dataset, "L-S0")
    assert sp.plant_area_m2 == 600
    assert sp.blocked_area_m2 == 60  # one 30 x 2 corridor
    assert sp.usable_area_m2 == 540
    assert sp.required_area_m2 == 270
    assert sp.slack_area_m2 == 270
    assert sp.utilization == pytest.approx(0.5)
    assert sp.fits_in_usable_area
    assert sp.feasible_assignment_count == 6  # 3! orderings, all slots identical 10 x 9
    assert not sp.count_truncated


def test_space_fixed_department_reduces_count(tiny_dataset: FlowForgeDataset) -> None:
    depts = tuple(
        d.model_copy(update={"fixed": d.department_id == "D01"}) for d in tiny_dataset.departments
    )
    ds = tiny_dataset.model_copy(update={"departments": depts})
    assert compatible_slots(ds, "L-S0")["D01"] == ("SL01",)
    assert analyze_space(ds, "L-S0").feasible_assignment_count == 2  # D02/D03 swap only


def test_space_hard_separation_reduces_count(tiny_dataset: FlowForgeDataset) -> None:
    hard = Relationship(
        relation_id="REL-D01-D03",
        department_a="D01",
        department_b="D03",
        closeness=Closeness.X,
        reason_code="SAFETY",
        reason="test",
        hard_constraint=True,
        min_separation_m=1.0,
    )
    rels = tuple(
        hard if r.relation_id == hard.relation_id else r for r in tiny_dataset.relationships
    )
    ds = tiny_dataset.model_copy(update={"relationships": rels})
    # gaps: SL01-SL02 = 0, SL01-SL03 = 2, SL02-SL03 = 2. D01/D03 need a gap >= 1:
    # ordered slot pairs (SL01,SL03) (SL03,SL01) (SL02,SL03) (SL03,SL02); D02 takes the rest.
    assert analyze_space(ds, "L-S0").feasible_assignment_count == 4


def test_space_cap_truncates(tiny_dataset: FlowForgeDataset) -> None:
    sp = analyze_space(tiny_dataset, "L-S0", count_cap=2)
    assert sp.count_truncated
    assert sp.feasible_assignment_count == 2
    assert sp.assignment_exists


def test_space_no_assignment_when_department_does_not_fit(tiny_dataset: FlowForgeDataset) -> None:
    big = tiny_dataset.departments[0].model_copy(update={"width_m": 11, "area_m2": 99})
    ds = tiny_dataset.model_copy(update={"departments": (big, *tiny_dataset.departments[1:])})
    sp = analyze_space(ds, "L-S0")
    assert not sp.assignment_exists
    assert sp.feasible_assignment_count == 0


def test_space_over_capacity_reported(tiny_dataset: FlowForgeDataset) -> None:
    ds = tiny_dataset.model_copy(
        update={"plant": tiny_dataset.plant.model_copy(update={"width_m": 5.0})}
    )
    sp = analyze_space(ds, "L-S0")
    assert not sp.fits_in_usable_area


def test_space_generated_dataset_facts(dataset: FlowForgeDataset) -> None:
    sp = analyze_space(dataset, "L-S0")
    assert sp.required_area_m2 == pytest.approx(2240)
    assert sp.usable_area_m2 == pytest.approx(2280)
    assert sp.fits_in_usable_area
    assert all(abs(d.footprint_deviation_ratio) <= 0.02 for d in sp.departments)
    assert sp.assignment_exists  # the baseline itself is feasible


# ------------------------------------------------------------------ graph
def test_relationship_graph_tiny(tiny_dataset: FlowForgeDataset, slp_config: SlpConfig) -> None:
    ft = build_from_to(tiny_dataset)
    g = build_relationship_graph(
        tiny_dataset.departments, tiny_dataset.relationships, slp_config.relationship_weights, ft
    )
    assert g.graph["geometric"] is False
    assert sorted(g.nodes) == ["D01", "D02", "D03"]
    assert g.number_of_edges() == 3
    assert g["D01"]["D02"]["rel_weight"] == 16.0
    assert g["D01"]["D03"]["flow_units_per_day"] == 40.0
    assert g["D01"]["D03"]["closeness"] == "U"
    assert strongest_edges(g, 2) == [("D01", "D02", 16.0), ("D02", "D03", 16.0)]
    assert "x" not in g.nodes["D01"]  # nodes carry no coordinates


def test_graph_rejects_unknown_department(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    with pytest.raises(ValueError, match="unknown department"):
        build_relationship_graph(
            tiny_dataset.departments[:2],
            tiny_dataset.relationships,
            slp_config.relationship_weights,
        )


# ------------------------------------------------------------------ diagnostics
def _diag(ds: FlowForgeDataset, cfg: SlpConfig, rels: tuple[Relationship, ...] | None = None):  # type: ignore[no-untyped-def]
    ft = build_from_to(ds)
    qual = rels if rels is not None else ds.relationships
    return diagnose_layout(
        ds,
        "L-S0",
        ft,
        qual,
        derive_flow_relationships(ft, cfg.flow_thresholds),
        cfg,
        space=analyze_space(ds, "L-S0"),
    )


def test_diagnostics_cost_hand_calculated(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    rep = _diag(tiny_dataset, slp_config)
    # centroids: D01 (5, 4.5)  D02 (15, 4.5)  D03 (5, 15.5)
    # D01->D02: 10 m * 50 = 500;  D02->D03: (10 + 11) = 21 m * 50 = 1050;  D01->D03: 11 m * 10 = 110
    assert [(p.from_id, p.to_id, p.distance_m, p.cost_per_day) for p in rep.pair_costs] == [
        ("D02", "D03", 21.0, 1050.0),
        ("D01", "D02", 10.0, 500.0),
        ("D01", "D03", 11.0, 110.0),
    ]
    assert rep.approx_handling_cost_per_day == pytest.approx(1660.0)
    assert rep.distance_method == "APPROXIMATE_MANHATTAN_CENTROID"
    assert not rep.has_errors
    assert "REL_TOO_FAR" not in codes(rep)  # all gaps (0, 2, 2 m) are within the 5 m limit


def test_diagnostics_flags_rel_too_far(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    tight = slp_config.model_copy(
        update={"proximity": slp_config.proximity.model_copy(update={"max_gap_a_m": 1.0})}
    )
    rep = _diag(tiny_dataset, tight)
    msgs = [f.message for f in rep.findings if f.code == "REL_TOO_FAR"]
    assert len(msgs) == 1
    assert msgs[0].startswith("D02/D03 rated A")  # gap 2 m > 1 m; D01/D02 touch (gap 0)


def test_diagnostics_hard_violation_is_error(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    hard = Relationship(
        relation_id="REL-D01-D03",
        department_a="D01",
        department_b="D03",
        closeness=Closeness.X,
        reason_code="SAFETY",
        reason="test",
        hard_constraint=True,
        min_separation_m=5.0,
    )
    rels = tuple(
        hard if r.relation_id == hard.relation_id else r for r in tiny_dataset.relationships
    )
    rep = _diag(tiny_dataset, slp_config, rels)
    assert rep.has_errors
    assert any(
        f.code == "HARD_SEPARATION_VIOLATED" and f.level is FindingLevel.ERROR for f in rep.findings
    )


def test_diagnostics_soft_x_too_close(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    soft = Relationship(
        relation_id="REL-D01-D03",
        department_a="D01",
        department_b="D03",
        closeness=Closeness.X,
        reason_code="CONTAMINATION",
        reason="test",
    )
    rels = tuple(
        soft if r.relation_id == soft.relation_id else r for r in tiny_dataset.relationships
    )
    rep = _diag(tiny_dataset, slp_config, rels)
    assert "X_TOO_CLOSE" in codes(rep)
    assert not rep.has_errors


def test_diagnostics_markdown_labels_approximation(
    tiny_dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    md = _diag(tiny_dataset, slp_config).to_markdown()
    assert "APPROXIMATE_MANHATTAN_CENTROID" in md
    assert "not a measurement" in md
    assert "| D02 | D03 |" in md


def test_diagnostics_on_generated_baseline(
    dataset: FlowForgeDataset, slp_config: SlpConfig
) -> None:
    rep = _diag(dataset, slp_config)
    assert not rep.has_errors  # the baseline honours the hard D05/D09 separation
    assert "ASSIGNMENT_FREEDOM" in codes(rep)
    assert rep.approx_handling_cost_per_day > 0
