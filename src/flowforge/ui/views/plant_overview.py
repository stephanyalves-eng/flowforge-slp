"""Plant Overview: plant facts, baseline plan with flows, departments."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from flowforge.ui.components import show_layout
from flowforge.ui.state import require_study, setup_page


def render() -> None:
    setup_page("Plant Overview")
    study = require_study()
    ds, meta = study.dataset, study.meta
    c = st.columns(5)
    c[0].metric("Plant area (m2)", f"{ds.plant.area_m2:,.0f}")
    c[1].metric("Departments", len(ds.departments))
    c[2].metric("Products", len(ds.products))
    c[3].metric("Demand (units/day)", f"{sum(p.demand_per_day for p in ds.products):,.0f}")
    c[4].metric("Working h/day", f"{meta['working_hours_per_day']:g}")
    st.caption(
        f"Dataset {meta['dataset_id']} (schema {meta['schema_version']}, seed "
        f"{meta['dataset_seed']}); study {meta['study_hash'][:12]}."
    )
    show_flows = st.toggle("Show material flows", value=True, key="overview-flows")
    show_layout(
        study,
        str(meta["reference_scenario"]),
        show_flows=show_flows,
        key="overview",
        compare_to_baseline=False,
    )
    st.subheader("Departments")
    st.dataframe(
        pd.DataFrame([d.model_dump() for d in ds.departments]), width="stretch", hide_index=True
    )
    st.subheader("Resources")
    res = pd.DataFrame([r.model_dump(mode="json") for r in ds.resources])
    st.dataframe(res, width="stretch", hide_index=True)
