"""Streamlit entry point (Foundation placeholder). Run: uv run streamlit run app/Home.py"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from flowforge.core.config import load_plant_config
from flowforge.data.generator import generate_dataset

ROOT = Path(__file__).resolve().parents[1]

st.set_page_config(page_title="FlowForge SLP", layout="wide")
st.title("FlowForge SLP")
st.warning(
    "SYNTHETIC DATA. Foundation phase: SLP, optimization and simulation engines are not "
    "implemented yet."
)

ds = generate_dataset(load_plant_config(ROOT / "configs" / "plant.yaml"))
col1, col2, col3 = st.columns(3)
col1.metric("Plant area (m²)", f"{ds.plant.area_m2:,.0f}")
col2.metric("Departments", len(ds.departments))
col3.metric("Product families", len({p.family for p in ds.products}))
st.dataframe([d.model_dump() for d in ds.departments], width="stretch")
