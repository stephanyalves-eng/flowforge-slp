"""Shared app plumbing: study location, cached loading, page setup and error states."""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

from flowforge.analytics.study import META_NAME, Study, compute_study, load_study, write_study
from flowforge.ui.theme import load_theme

ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC_BANNER = (
    "SYNTHETIC (fictitious) data. Nothing on these pages is a measurement of a real plant."
)


def study_dir() -> Path:
    return Path(os.environ.get("FLOWFORGE_STUDY_DIR", ROOT / "data" / "processed" / "study"))


def dataset_dir() -> Path | None:
    env = os.environ.get("FLOWFORGE_DATASET_DIR")
    return Path(env) if env else None


@st.cache_resource(show_spinner="Loading study")
def _load(study: str, dataset: str | None, stamp: float) -> Study:
    del stamp  # part of the cache key: reload when the study files change
    return load_study(Path(study), Path(dataset) if dataset else None)


def setup_page(title: str) -> None:
    st.set_page_config(page_title=f"{title} | FlowForge SLP", layout="wide")
    st.title(title)
    st.warning(SYNTHETIC_BANNER)
    st.caption(f"Visual theme: {load_theme().status}.")


def _build_ui(reason: str) -> None:
    st.error(reason)
    st.markdown(
        "Build the study from the command line:\n\n"
        "`uv run python scripts/build_study.py`\n\n"
        "or build a quick one here (fewer replications means wider intervals)."
    )
    reps = st.number_input("Replications", min_value=2, max_value=60, value=5, step=1)
    if st.button("Build study now"):
        out = study_dir()
        with st.spinner("Optimizing and simulating (about a minute)"):
            study = compute_study(
                ROOT / "configs" / "plant_ff-slp-002.yaml",
                ROOT / "configs" / "optimization.yaml",
                ROOT / "configs" / "simulation.yaml",
                replications=int(reps),
            )
            write_study(study, out)
        st.cache_resource.clear()
        st.rerun()


def require_study() -> Study:
    """The loaded study, or an explanatory error state (and ``st.stop``) when unavailable."""
    out = study_dir()
    meta = out / META_NAME
    if not meta.exists():
        _build_ui(f"No study found in `{out}`.")
        st.stop()
    try:
        return _load(str(out), str(dataset_dir()) if dataset_dir() else None, meta.stat().st_mtime)
    except (FileNotFoundError, ValueError) as exc:
        _build_ui(f"The study could not be loaded: {exc}")
        st.stop()
