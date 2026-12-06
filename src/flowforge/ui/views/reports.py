"""Reports: downloads (report, CSV/Parquet exports, Power BI), KPI dictionary, SQL explorer."""

from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

from flowforge.analytics.kpis import kpi_definitions_frame
from flowforge.analytics.store import CANNED_QUERIES, connect, run_select
from flowforge.reporting.export import export_powerbi, study_tables_zip, zip_directory
from flowforge.reporting.report import build_report
from flowforge.ui.state import require_study, setup_page


def render() -> None:
    setup_page("Reports")
    study = require_study()
    report = build_report(study)
    st.subheader("Downloads")
    c = st.columns(3)
    c[0].download_button(
        "Report (Markdown)", report.encode("utf-8"), "flowforge_report.md", "text/markdown"
    )
    c[1].download_button(
        "Study tables (CSV zip)", study_tables_zip(study), "study_tables.zip", "application/zip"
    )
    with tempfile.TemporaryDirectory() as tmp:
        export_powerbi(study, Path(tmp))
        c[2].download_button(
            "Power BI star schema (CSV + Parquet zip)",
            zip_directory(Path(tmp)),
            "powerbi_star_schema.zip",
            "application/zip",
        )
    st.caption("All exports carry the SYNTHETIC flag, the study hash and a checksum manifest.")
    st.subheader("Report preview")
    st.markdown(report)
    st.subheader("KPI definitions")
    st.dataframe(kpi_definitions_frame(), width="stretch", hide_index=True)
    st.subheader("SQL explorer (read-only, DuckDB)")
    st.caption("Tables: " + ", ".join(study.tables))
    preset = st.selectbox("Example query", list(CANNED_QUERIES))
    sql = st.text_area("SQL (single SELECT)", CANNED_QUERIES[preset], key=f"sql-{preset}")
    if st.button("Run query"):
        try:
            st.dataframe(run_select(connect(study), sql), width="stretch", hide_index=True)
        except Exception as exc:  # DuckDB raises several error types for bad SQL
            st.error(f"Query failed: {exc}")
