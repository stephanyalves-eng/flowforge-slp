"""Data Manager: validate the bundled dataset or an uploaded export; browse and download tables."""

from __future__ import annotations

import io
import tempfile
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from flowforge.analytics.runs import RunSettings, run_and_store
from flowforge.analytics.study import Study
from flowforge.core.config import (
    load_optimization_config,
    load_plant_config,
    load_simulation_config,
)
from flowforge.core.schemas import FlowForgeDataset
from flowforge.data.export import TABLES, table_frame
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import load_dataset, validate_all, verify_manifest
from flowforge.ui.state import ROOT, activate_study, optional_study, setup_page

NL = chr(10)
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
RUNS_ROOT = ROOT / "data" / "processed" / "app_runs"


def safe_extract(data: bytes, target: Path) -> None:
    """Extract a zip into ``target`` refusing paths that escape it or oversized archives."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        if sum(i.file_size for i in zf.infolist()) > MAX_UPLOAD_BYTES:
            raise ValueError("archive is larger than 50 MB when extracted")
        root = target.resolve()
        for info in zf.infolist():
            dest = (target / info.filename).resolve()
            if root != dest and root not in dest.parents:
                raise ValueError(f"unsafe path in archive: {info.filename}")
        zf.extractall(target)


def load_uploaded(data: bytes) -> tuple[FlowForgeDataset | None, list[str]]:
    """Dataset from an exported zip (manifest checked) plus a list of problems."""
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        try:
            safe_extract(data, target)
        except (zipfile.BadZipFile, ValueError) as exc:
            return None, [f"cannot read archive: {exc}"]
        root = (
            target
            if (target / "manifest.json").exists()
            else next((p.parent for p in target.rglob("manifest.json")), target)
        )
        if not (root / "manifest.json").exists():
            return None, ["archive has no manifest.json"]
        problems = verify_manifest(root)
        if problems:
            return None, problems
        try:
            return load_dataset(root, validate=False), []
        except (ValueError, KeyError) as exc:
            return None, [f"dataset could not be parsed: {exc}"]


def show_validation(ds: FlowForgeDataset) -> None:
    report = validate_all(ds)
    c = st.columns(3)
    c[0].metric("Errors", len(report.errors))
    c[1].metric("Warnings", len(report.warnings))
    c[2].metric("Synthetic", "yes" if ds.provenance.is_synthetic else "NO")
    if report.ok:
        st.success("Dataset passed all cross-table and geometry checks.")
    for i in report.errors:
        st.error(f"[{i.code}] {i.message}")
    for i in report.warnings:
        st.warning(f"[{i.code}] {i.message}")


def _source_dataset(study: Study | None) -> FlowForgeDataset | None:
    options = ["Default plant (configs/plant_ff-slp-002.yaml)", "Upload an exported dataset (.zip)"]
    if study is not None:
        options.insert(0, "Dataset of the active study")
    source = st.radio("Dataset", options)
    if source.startswith("Dataset of"):
        assert study is not None
        return study.dataset
    if source.startswith("Default"):
        return generate_dataset(load_plant_config(ROOT / "configs" / "plant_ff-slp-002.yaml"))
    up = st.file_uploader("Zip exported by scripts/generate_dataset.py", type=["zip"])
    if up is None:
        st.info("Choose a zip to validate and simulate it. The active study is not changed.")
        return None
    ds, problems = load_uploaded(up.getvalue())
    for p in problems:
        st.error(p)
    return ds


def run_form(ds: FlowForgeDataset) -> None:
    """Run settings, then optimize and simulate this dataset; the result becomes active."""
    opt = load_optimization_config(ROOT / "configs" / "optimization.yaml")
    sim = load_simulation_config(ROOT / "configs" / "simulation.yaml")
    base = RunSettings.from_configs(opt, sim)
    st.subheader("Run study on this dataset")
    st.caption(
        "Optimizes the layouts (S0, S1, S2, S3 frontier) and simulates each one. Settings are "
        "protocol parameters only; the model itself uses the dataset values."
    )
    with st.form("run-settings"):
        c = st.columns(3)
        reps = c[0].number_input("Replications", 2, 200, base.replications, 1)
        seed = c[1].number_input("Base seed", 0, 2**31 - 1, base.base_seed, 1)
        conf = c[2].number_input("Confidence level", 0.80, 0.99, base.confidence_level, 0.01)
        c = st.columns(3)
        crn = c[0].checkbox("Common random numbers", base.common_random_numbers)
        warm = c[1].number_input("Warm-up (h)", 0.0, 1000.0, base.warmup_h, 1.0)
        budget = c[2].number_input(
            "Selected relocation budget (departments, 0 = none)",
            0,
            50,
            base.selected_relocation_budget or 0,
            1,
        )
        c = st.columns(3)
        horizon = c[0].number_input(
            "Horizon override (h, 0 = from plant calendar)", 0.0, 100000.0, 0.0
        )
        hours = c[1].number_input("Working h/day override (0 = from plant)", 0.0, 24.0, 0.0)
        limit = c[2].number_input("Solver time limit (s)", 1.0, 600.0, base.solver_time_limit_s)
        go = st.form_submit_button("Run study")
    if not go:
        return
    try:
        settings = RunSettings(
            replications=int(reps),
            base_seed=int(seed),
            common_random_numbers=crn,
            confidence_level=float(conf),
            warmup_h=float(warm),
            horizon_h=float(horizon) or None,
            working_hours_per_day=float(hours) or None,
            selected_relocation_budget=int(budget) or None,
            solver_time_limit_s=float(limit),
        )
    except ValueError as exc:
        st.error(f"Invalid settings: {exc}")
        return
    with st.status("Optimizing and simulating", expanded=True) as status:
        try:
            _, out = run_and_store(ds, settings, opt, sim, RUNS_ROOT, progress=st.write)
        except ValueError as exc:
            status.update(label="Run failed", state="error")
            st.error(str(exc))
            return
        status.update(label="Study ready", state="complete")
    activate_study(out)
    st.success(f"Active study: `{out.name}`. Open any page to see it.")


def render() -> None:
    setup_page("Data Manager")
    study = optional_study()
    ds = _source_dataset(study)
    if ds is None:
        return
    st.subheader("Validation")
    show_validation(ds)
    if validate_all(ds).ok:
        run_form(ds)
    st.subheader("Provenance")
    st.json(ds.provenance.model_dump(mode="json"), expanded=False)
    st.subheader("Tables")
    name = st.selectbox("Table", list(TABLES))
    frame: pd.DataFrame = table_frame(ds, name)
    st.dataframe(frame, width="stretch", hide_index=True)
    st.download_button(
        f"Download {name}.csv",
        frame.to_csv(index=False, lineterminator=NL).encode("utf-8"),
        file_name=f"{name}.csv",
        mime="text/csv",
    )
