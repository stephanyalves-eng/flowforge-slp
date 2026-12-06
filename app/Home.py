"""FlowForge SLP entry point. Run: uv run streamlit run app/Home.py"""

from __future__ import annotations

import streamlit as st

from flowforge.ui.state import ROOT, optional_study, setup_page

PAGES = (
    (
        "pages/1_Plant_Overview.py",
        "Plant Overview",
        "Plan, material flows, departments, resources.",
    ),
    (
        "pages/2_Data_Manager.py",
        "Data Manager",
        "Validate a dataset, set run parameters, simulate.",
    ),
    ("pages/3_SLP_Analysis.py", "SLP Analysis", "From-To chart, relationships, diagnostics."),
    (
        "pages/4_Layout_Optimizer.py",
        "Layout Optimizer",
        "Scenarios S0 to S3, solver claims, payback.",
    ),
    ("pages/5_Simulation_Lab.py", "Simulation Lab", "Results with confidence intervals."),
    (
        "pages/6_Scenario_Comparison.py",
        "Scenario Comparison",
        "Plans side by side, paired differences.",
    ),
    ("pages/7_Reports.py", "Reports", "Downloads, Power BI export, SQL explorer."),
)
HERO = next(
    (p for p in (ROOT / "assets" / "brand").glob("home-hero.*") if p.suffix in {".jpg", ".png"}),
    None,
)
DEMO = ROOT / "docs" / "media" / "video" / "flowforge-slp-demo-long.mp4"


def main() -> None:
    setup_page("FlowForge SLP", kicker="Industrial layout optimization")
    if HERO:
        st.image(str(HERO), width="stretch")
    st.markdown(
        '<p class="ff-lede">Systematic Layout Planning, CP-SAT optimization and discrete-event '
        "simulation on a synthetic factory. Every scenario is compared on planned handling "
        "cost, simulated lead time with confidence intervals, and investment payback.</p>",
        unsafe_allow_html=True,
    )
    study = optional_study()
    if study is None:
        st.info("No study is loaded yet. Open Data Manager to run one on a dataset.")
    else:
        m = study.meta
        c = st.columns(4)
        c[0].metric("Scenarios", len(study.scenario_ids))
        c[1].metric("Replications", m["simulation"]["replications"])
        c[2].metric("Selected S3", study.selected_scenario or "none")
        c[3].metric("Dataset", m["dataset_id"])
    if DEMO.exists():
        st.subheader("Watch the demo")
        st.video(str(DEMO))
        st.caption(
            "Narrated walkthrough (1 min 13 s, English captions). Synthetic data; "
            "the narration voice is an ElevenLabs stock voice."
        )
    st.subheader("Navigate the solution")
    cols = st.columns(4)
    for i, (path, label, text) in enumerate(PAGES):
        with cols[i % 4]:
            st.markdown(
                f'<div class="ff-card"><b>{label}</b><p>{text}</p></div>', unsafe_allow_html=True
            )
            st.page_link(path, label=f"Open {label}")


main()
