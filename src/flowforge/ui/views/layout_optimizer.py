"""Layout Optimizer: scenarios, solver status and claims, frontier and layout plans."""

from __future__ import annotations

import streamlit as st

from flowforge.ui.charts import frontier_figure, payback_figure, scenario_cost_figure
from flowforge.ui.components import show_layout
from flowforge.ui.state import require_study, setup_page

CLAIM_TEXT = {
    "not_applicable": "baseline, not optimized",
    "local_optimum_only": "local optimum only (heuristic, no global guarantee)",
    "proven_optimal_scaled_model": "proven optimal for the stated scaled CP-SAT model",
    "not_proven": "feasible, optimality NOT proven",
}


def render() -> None:
    setup_page("Layout Optimizer")
    study = require_study()
    sc = study.tables["scenarios"]
    st.caption(
        "Objective: handling cost per day from the dataset (flows x cost per unit-metre x routed "
        "distance). Relocation prices (fictitious) come from the dataset and give investment and "
        "payback per scenario; the optimization itself does not trade them off, so the selected "
        "point is an owner decision."
    )
    c = st.columns(3)
    best = sc.sort_values("handling_cost_per_day").iloc[0]
    c[0].metric("Baseline cost/day", f"{sc.iloc[0]['handling_cost_per_day']:,.1f}")
    c[1].metric(
        f"Lowest cost ({best['scenario_id']})",
        f"{best['handling_cost_per_day']:,.1f}",
        f"{best['handling_cost_per_day'] - sc.iloc[0]['handling_cost_per_day']:,.1f}",
        delta_color="inverse",
    )
    c[2].metric("Selected S3 point", study.selected_scenario or "none")
    table = sc.assign(
        verified_by_enumeration=sc["verified_by_enumeration"].map(
            lambda v: "not attempted" if v is None or v != v else str(bool(v))
        )
    )
    st.dataframe(
        table[
            [
                "scenario_id",
                "method",
                "status",
                "optimality_claim",
                "verified_by_enumeration",
                "handling_cost_per_day",
                "relative_to_baseline",
                "relocated_departments",
                "relocated_area_m2",
                "relocated",
                "gap",
                "runtime_s",
                "selected",
            ]
        ],
        width="stretch",
        hide_index=True,
    )
    left, right = st.columns(2)
    left.plotly_chart(scenario_cost_figure(sc), width="stretch", key="cost-bars")
    right.plotly_chart(frontier_figure(sc), width="stretch", key="frontier")
    fin = study.tables["financials"]
    if len(fin):
        st.subheader("Investment and payback (fictitious prices, undiscounted)")
        st.dataframe(fin, width="stretch", hide_index=True)
        st.plotly_chart(payback_figure(fin), width="stretch", key="payback")
    scenario = st.selectbox(
        "Scenario to inspect",
        list(study.scenario_ids),
        index=list(study.scenario_ids).index(study.selected_scenario)
        if study.selected_scenario in study.scenario_ids
        else 0,
    )
    row = sc.set_index("scenario_id").loc[scenario]
    st.info(
        f"{row['description']}. Status {row['status']}; claim: "
        f"{CLAIM_TEXT.get(str(row['optimality_claim']), row['optimality_claim'])}."
    )
    show_flows = st.toggle("Show material flows", value=True, key="opt-flows")
    show_layout(study, scenario, show_flows=show_flows, key="optimizer")
    with st.expander("Solver notes"):
        st.write(row["solver_notes"])
        st.write(f"Runtime {row['runtime_s']:.2f} s; relocated: {row['relocated'] or 'none'}.")
