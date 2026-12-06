"""SLP Analysis: From-To, product quantity, relationships and diagnostics."""

from __future__ import annotations

import streamlit as st

from flowforge.core.config import load_slp_config
from flowforge.slp.diagnostics import diagnose_layout
from flowforge.slp.from_to import build_from_to, dominant_flows, product_quantity_analysis
from flowforge.slp.relationships import compare_relationships, derive_flow_relationships
from flowforge.slp.space_requirements import analyze_space
from flowforge.ui.charts import from_to_figure
from flowforge.ui.state import ROOT, require_study, setup_page


def render() -> None:
    setup_page("SLP Analysis")
    study = require_study()
    ds = study.dataset
    cfg = load_slp_config(ROOT / "configs" / "slp.yaml")
    ft = build_from_to(ds)
    kind = st.selectbox(
        "From-To matrix", ["units_per_day", "trips_per_day", "handling_cost_per_m_day"]
    )
    frame = ft.to_frame(kind)
    st.plotly_chart(from_to_figure(frame, f"From-To: {kind}"), width="stretch", key="fromto")
    with st.expander("Matrix as a table (text alternative)"):
        st.dataframe(frame, width="stretch")
    st.subheader("Dominant flows")
    top = dominant_flows(ft, cfg.dominant_flow_cumulative_share)
    st.dataframe(
        [
            {"from": f.from_id, "to": f.to_id, "units_per_day": f.units_per_day, "share": f.share}
            for f in top
        ],
        width="stretch",
        hide_index=True,
    )
    st.subheader("Product quantity (ABC)")
    st.dataframe(product_quantity_analysis(ds, cfg.abc_cumulative_shares), width="stretch")
    st.subheader("Relationships: judgment vs flow")
    derived = derive_flow_relationships(ft, cfg.flow_thresholds)
    disc = compare_relationships(ds.relationships, derived, ft, cfg.discrepancy_min_level_gap)
    st.caption(
        "Qualitative judgments (placeholders awaiting review) and flow-derived closeness are kept "
        "separate; the list shows where they disagree. The relationship diagram is not a "
        "feasible layout."
    )
    st.dataframe(
        [
            {
                "a": d.department_a,
                "b": d.department_b,
                "judgment": d.qualitative.value,
                "flow_derived": d.flow_derived.value,
                "flow_units_per_day": d.flow_units_per_day,
                "kind": d.kind.value,
            }
            for d in disc
        ],
        width="stretch",
        hide_index=True,
    )
    st.subheader("Diagnostics of a layout")
    scenario = st.selectbox("Scenario", list(study.scenario_ids), key="slp-scenario")
    report = diagnose_layout(
        ds,
        study.layout_of(scenario),
        ft,
        ds.relationships,
        derived,
        cfg,
        disc,
        analyze_space(ds, str(study.meta["baseline_layout_id"])),
    )
    st.caption(
        f"Distance method `{report.distance_method}` (centroid Manhattan approximation; the "
        "optimization uses routed distances)."
    )
    for f in report.findings:
        (
            st.error
            if f.level.value == "error"
            else st.warning
            if f.level.value == "warning"
            else st.info
        )(f"[{f.code}] {f.message}")
    if not report.findings:
        st.success("No findings.")
    st.dataframe(
        [
            {
                "from": p.from_id,
                "to": p.to_id,
                "units_per_day": p.units_per_day,
                "distance_m": p.distance_m,
                "cost_per_day": p.cost_per_day,
            }
            for p in report.pair_costs[:10]
        ],
        width="stretch",
        hide_index=True,
    )
