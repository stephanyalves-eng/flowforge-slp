"""FlowForge SLP entry point. Run: uv run streamlit run app/Home.py"""

from __future__ import annotations

import streamlit as st

from flowforge.ui.state import require_study, setup_page


def main() -> None:
    setup_page("FlowForge SLP")
    study = require_study()
    m = study.meta
    st.markdown(
        "Industrial layout optimization with Systematic Layout Planning, CP-SAT/CRAFT and "
        "discrete-event simulation. Use the pages in the sidebar:"
    )
    st.markdown(
        "- **Plant Overview**: plan, flows, departments and resources\n"
        "- **Data Manager**: validate and browse datasets\n"
        "- **SLP Analysis**: From-To, relationships, diagnostics\n"
        "- **Layout Optimizer**: scenarios S0-S3, solver status, frontier\n"
        "- **Simulation Lab**: results with confidence intervals\n"
        "- **Scenario Comparison**: side-by-side plans and paired differences\n"
        "- **Reports**: downloads, Power BI export, SQL explorer"
    )
    c = st.columns(4)
    c[0].metric("Scenarios", len(study.scenario_ids))
    c[1].metric("Replications", m["simulation"]["replications"])
    c[2].metric("Selected S3", study.selected_scenario or "none")
    c[3].metric("Dataset", m["dataset_id"])


main()
