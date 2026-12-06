"""Shared app plumbing: study location, cached loading, page setup and error states."""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

from flowforge.analytics.study import META_NAME, Study, compute_study, load_study, write_study
from flowforge.ui import styles
from flowforge.ui.theme import load_theme

ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC_BANNER = (
    "SYNTHETIC (fictitious) data. Nothing on these pages is a measurement of a real plant."
)


ACTIVE_KEY = "active_study_dir"


def study_dir() -> Path:
    """The study chosen in this session (Data Manager run), else the environment/default."""
    active = st.session_state.get(ACTIVE_KEY)
    if active:
        return Path(str(active))
    return Path(os.environ.get("FLOWFORGE_STUDY_DIR", ROOT / "data" / "processed" / "study"))


def dataset_dir() -> Path | None:
    if st.session_state.get(ACTIVE_KEY):
        return None  # a study written by the app carries its own dataset
    env = os.environ.get("FLOWFORGE_DATASET_DIR")
    return Path(env) if env else None


def activate_study(path: Path) -> None:
    st.session_state[ACTIVE_KEY] = str(path)


@st.cache_resource(show_spinner="Loading study")
def _load(study: str, dataset: str | None, stamp: float) -> Study:
    del stamp  # part of the cache key: reload when the study files change
    return load_study(Path(study), Path(dataset) if dataset else None)


def setup_page(title: str, kicker: str | None = None) -> None:
    """Page frame: brand band, titled section with the accent rule, synthetic-data notice."""
    theme = load_theme()
    st.set_page_config(page_title=f"{title} | FlowForge SLP", layout="wide")
    st.markdown(styles.css(theme), unsafe_allow_html=True)
    st.markdown(styles.header(theme), unsafe_allow_html=True)
    st.markdown(styles.title_block(title, kicker), unsafe_allow_html=True)
    st.title(title)
    st.markdown(
        styles.notice(SYNTHETIC_BANNER + f" Visual theme: {theme.status}."), unsafe_allow_html=True
    )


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


def optional_study() -> Study | None:
    """The loaded study or None when none is available (no error state, no stop)."""
    meta = study_dir() / META_NAME
    if not meta.exists():
        return None
    try:
        return _load(
            str(study_dir()), str(dataset_dir()) if dataset_dir() else None, meta.stat().st_mtime
        )
    except (FileNotFoundError, ValueError):
        return None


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
