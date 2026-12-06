"""Scenario Comparison: pick scenarios, compare plans, KPIs and uncertainty."""

from __future__ import annotations

import streamlit as st

from flowforge.analytics.kpis import (
    KPI_DEFINITIONS,
    SIM_KPIS,
    paired_vs_reference,
    scenario_kpi_table,
)
from flowforge.ui.charts import paired_figure
from flowforge.ui.components import show_layout
from flowforge.ui.state import require_study, setup_page

MAX_SCENARIOS = 4


def render() -> None:
    setup_page("Scenario Comparison")
    study = require_study()
    ids = list(study.scenario_ids)
    ref_default = str(study.meta["reference_scenario"])
    default = [x for x in (ref_default, study.selected_scenario, "S2") if x in ids]
    chosen = st.multiselect(
        f"Scenarios (2 to {MAX_SCENARIOS})", ids, default=list(dict.fromkeys(default))
    )
    if len(chosen) < 2:
        st.info("Select at least two scenarios to compare.")
        return
    if len(chosen) > MAX_SCENARIOS:
        st.error(f"Select at most {MAX_SCENARIOS} scenarios.")
        return
    reference = st.selectbox("Reference", chosen, index=0)
    for row in range(0, len(chosen), 2):  # two plans per row keep each one readable
        cols = st.columns(2)
        for col, sid in zip(cols, chosen[row : row + 2], strict=False):
            with col:
                show_layout(study, sid, show_flows=False, key=f"cmp-{sid}", height=330)
    table = scenario_kpi_table(study, chosen).set_index("scenario_id")
    names = {k.kpi_id: f"{k.name} ({k.unit})" for k in KPI_DEFINITIONS}
    names.update({"handling_cost_planned": "Planned handling cost (currency/day)"})
    st.subheader("KPIs (simulated values are means over replications)")
    st.dataframe(table.rename(columns=names).T, width="stretch")
    others = [s for s in chosen if s != reference]
    paired = paired_vs_reference(study, reference, others)
    metric = st.selectbox("Paired metric", list(SIM_KPIS), key="cmp-metric")
    st.plotly_chart(paired_figure(paired, metric), width="stretch", key="cmp-paired")
    sig = paired[paired["ci_excludes_zero"]]
    st.subheader("Differences distinguishable from zero")
    if len(sig):
        st.dataframe(sig, width="stretch", hide_index=True)
    else:
        st.info("No simulated KPI differs from the reference beyond the confidence intervals.")
    vd = study.tables["vehicle_distance"]
    st.subheader("Vehicle distance (planned loaded, estimated empty)")
    st.dataframe(vd[vd["scenario_id"].isin(chosen)], width="stretch", hide_index=True)
