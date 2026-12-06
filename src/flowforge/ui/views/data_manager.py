"""Data Manager: validate the bundled dataset or an uploaded export; browse and download tables."""

from __future__ import annotations

import io
import tempfile
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from flowforge.core.schemas import FlowForgeDataset
from flowforge.data.export import TABLES, table_frame
from flowforge.data.ingestion import load_dataset, validate_all, verify_manifest
from flowforge.ui.state import require_study, setup_page

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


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


def render() -> None:
    setup_page("Data Manager")
    study = require_study()
    source = st.radio(
        "Dataset", ["Dataset of the current study", "Upload an exported dataset (.zip)"]
    )
    ds: FlowForgeDataset | None = study.dataset
    if source.startswith("Upload"):
        up = st.file_uploader("Zip exported by scripts/generate_dataset.py", type=["zip"])
        ds = None
        if up is not None:
            ds, problems = load_uploaded(up.getvalue())
            for p in problems:
                st.error(p)
        else:
            st.info("Choose a zip to validate it. The study keeps using its own dataset.")
    if ds is None:
        return
    st.subheader("Validation")
    show_validation(ds)
    st.subheader("Provenance")
    st.json(ds.provenance.model_dump(mode="json"), expanded=False)
    st.subheader("Tables")
    name = st.selectbox("Table", list(TABLES))
    frame: pd.DataFrame = table_frame(ds, name)
    st.dataframe(frame, width="stretch", hide_index=True)
    st.download_button(
        f"Download {name}.csv",
        frame.to_csv(index=False, lineterminator="\n").encode("utf-8"),
        file_name=f"{name}.csv",
        mime="text/csv",
    )
