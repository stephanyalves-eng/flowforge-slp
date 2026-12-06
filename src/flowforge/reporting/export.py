"""Power BI export: a star schema of clean CSV and Parquet files built from a study.

Dimensions (one row per member, unique key) and facts (foreign keys to the dimensions) follow
``docs/powerbi-spec.md``. Everything is exported as produced by the engines; nothing is
smoothed or imputed, and the ``meta`` table carries the SYNTHETIC flag and the study hash.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from flowforge.analytics.kpis import kpi_definitions_frame
from flowforge.analytics.study import Study
from flowforge.core.provenance import canonical_json, file_sha256
from flowforge.simulation.experiment import metric_unit

# table -> (primary key columns, {foreign key column: (dimension, dimension key)})
STAR_SCHEMA: dict[str, tuple[tuple[str, ...], dict[str, tuple[str, str]]]] = {
    "dim_scenario": (("scenario_id",), {}),
    "dim_department": (("department_id",), {}),
    "dim_product": (("product_id",), {}),
    "dim_slot": (("slot_id",), {}),
    "dim_kpi": (("kpi_id",), {}),
    "dim_sim_metric": (("metric",), {}),
    "fact_scenario_result": (
        ("scenario_id",),
        {"scenario_id": ("dim_scenario", "scenario_id")},
    ),
    "fact_layout_assignment": (
        ("scenario_id", "department_id"),
        {
            "scenario_id": ("dim_scenario", "scenario_id"),
            "department_id": ("dim_department", "department_id"),
            "slot_id": ("dim_slot", "slot_id"),
        },
    ),
    "fact_flow_cost": (
        ("scenario_id", "from_id", "to_id"),
        {
            "scenario_id": ("dim_scenario", "scenario_id"),
            "from_id": ("dim_department", "department_id"),
            "to_id": ("dim_department", "department_id"),
        },
    ),
    "fact_simulation_summary": (
        ("scenario_id", "metric"),
        {"scenario_id": ("dim_scenario", "scenario_id"), "metric": ("dim_sim_metric", "metric")},
    ),
    "fact_simulation_replication": (
        ("scenario_id", "replication", "metric"),
        {"scenario_id": ("dim_scenario", "scenario_id"), "metric": ("dim_sim_metric", "metric")},
    ),
    "fact_simulation_paired": (
        ("scenario_id", "reference", "metric"),
        {"scenario_id": ("dim_scenario", "scenario_id"), "metric": ("dim_sim_metric", "metric")},
    ),
    "fact_vehicle_distance": (
        ("scenario_id",),
        {"scenario_id": ("dim_scenario", "scenario_id")},
    ),
    "fact_offered_load": (
        ("scenario_id", "department_id"),
        {
            "scenario_id": ("dim_scenario", "scenario_id"),
            "department_id": ("dim_department", "department_id"),
        },
    ),
    "fact_geometry_issue": (
        ("scenario_id", "code", "message"),
        {"scenario_id": ("dim_scenario", "scenario_id")},
    ),
    "fact_financials": (
        ("scenario_id",),
        {"scenario_id": ("dim_scenario", "scenario_id")},
    ),
    "meta": (("study_hash",), {}),
}

_DEPT_SUFFIX = re.compile(r"_(D\d+)$")


def _metric_dimension(metrics: list[str]) -> pd.DataFrame:
    rows = []
    for m in sorted(set(metrics)):
        dept = _DEPT_SUFFIX.search(m)
        rows.append(
            {
                "metric": m,
                "unit": metric_unit(m),
                "department_id": dept.group(1) if dept else None,
                "base_metric": _DEPT_SUFFIX.sub("", m),
            }
        )
    return pd.DataFrame(rows)


def build_star_schema(study: Study) -> dict[str, pd.DataFrame]:
    t, ds = study.tables, study.dataset
    scen = t["scenarios"]
    reps = t["simulation_replications"]
    id_cols = {"scenario_id", "replication", "seed"}
    long = reps.melt(
        id_vars=sorted(id_cols & set(reps.columns)),
        var_name="metric",
        value_name="value",
    ).dropna(subset=["value"])
    summary, paired = t["simulation_summary"], t["simulation_paired"]
    metrics = sorted(set(long["metric"]) | set(summary["metric"]) | set(paired["metric"]))

    tables: dict[str, pd.DataFrame] = {
        "dim_scenario": scen[
            [
                "scenario_id",
                "layout_id",
                "description",
                "method",
                "status",
                "optimality_claim",
                "verified_by_enumeration",
                "selected",
            ]
        ].copy(),
        "dim_department": pd.DataFrame([d.model_dump(mode="json") for d in ds.departments]),
        "dim_product": pd.DataFrame([p.model_dump(mode="json") for p in ds.products]),
        "dim_slot": pd.DataFrame([s.model_dump(mode="json") for s in ds.slots]),
        "dim_kpi": kpi_definitions_frame(),
        "dim_sim_metric": _metric_dimension(metrics),
        "fact_scenario_result": scen[
            [
                "scenario_id",
                "handling_cost_per_day",
                "relative_to_baseline",
                "saving_per_day",
                "relocated_departments",
                "relocated_area_m2",
                "relocated",
                "best_bound",
                "gap",
                "runtime_s",
                "geometry_issues",
                "feasible",
            ]
        ].copy(),
        "fact_layout_assignment": t["layout_assignments"][
            ["scenario_id", "department_id", "slot_id"]
        ].copy(),
        "fact_flow_cost": t["flow_costs"].assign(flow=lambda d: d["from_id"] + " > " + d["to_id"]),
        "fact_simulation_summary": summary.copy(),
        "fact_simulation_replication": long[
            ["scenario_id", "replication", "seed", "metric", "value"]
        ],
        "fact_simulation_paired": paired.copy(),
        "fact_vehicle_distance": t["vehicle_distance"].copy(),
        "fact_offered_load": t["offered_load"].copy(),
        "fact_geometry_issue": t["geometry_issues"].copy(),
        "fact_financials": t["financials"].copy(),
        "meta": pd.DataFrame(
            [
                {
                    "study_hash": study.meta["study_hash"],
                    "dataset_id": study.meta["dataset_id"],
                    "is_synthetic": bool(study.meta["is_synthetic"]),
                    "schema_version": study.meta["schema_version"],
                    "model_version": study.meta["model_version"],
                    "generated_at": study.meta["generated_at"],
                    "replications": int(study.meta["simulation"]["replications"]),
                    "confidence_level": float(study.meta["simulation"]["confidence_level"]),
                    "common_random_numbers": bool(
                        study.meta["simulation"]["common_random_numbers"]
                    ),
                    "selected_s3": study.meta.get("selected_s3") or "",
                    "disclaimer": "SYNTHETIC (fictitious) data; not a measurement of a real plant.",
                }
            ]
        ),
    }
    return tables


def check_star_schema(tables: dict[str, pd.DataFrame]) -> list[str]:
    """Problems found in primary keys, foreign keys and missing tables (empty when sound)."""
    problems: list[str] = []
    for name, (pk, fks) in STAR_SCHEMA.items():
        if name not in tables:
            problems.append(f"missing table {name}")
            continue
        df = tables[name]
        miss = [c for c in (*pk, *fks) if c not in df.columns]
        if miss:
            problems.append(f"{name}: missing columns {miss}")
            continue
        if len(df) and df.duplicated(list(pk)).any():
            problems.append(f"{name}: duplicate primary key {pk}")
        for col, (dim, dim_key) in fks.items():
            if dim in tables and dim_key in tables[dim].columns:
                bad = set(df[col].dropna()) - set(tables[dim][dim_key])
                if bad:
                    problems.append(f"{name}.{col}: values not in {dim}: {sorted(bad)[:5]}")
    return problems


def export_powerbi(study: Study, out_dir: Path) -> Path:
    """Write the star schema as CSV + Parquet, a data dictionary and a checksum manifest."""
    tables = build_star_schema(study)
    problems = check_star_schema(tables)
    if problems:
        raise ValueError("star schema check failed: " + "; ".join(problems))
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, df in tables.items():
        csv = out_dir / f"{name}.csv"
        pq = out_dir / f"{name}.parquet"
        df.to_csv(csv, index=False, lineterminator="\n")
        df.to_parquet(pq, index=False)
        written += [csv, pq]
    dictionary = pd.DataFrame(
        [
            {
                "table": name,
                "column": col,
                "dtype": str(df[col].dtype),
                "primary_key": col in STAR_SCHEMA[name][0],
                "references": ".".join(STAR_SCHEMA[name][1][col])
                if col in STAR_SCHEMA[name][1]
                else "",
            }
            for name, df in tables.items()
            for col in df.columns
        ]
    )
    dpath = out_dir / "data_dictionary.csv"
    dictionary.to_csv(dpath, index=False, lineterminator="\n")
    written.append(dpath)
    manifest = {
        "study_hash": study.meta["study_hash"],
        "is_synthetic": True,
        "files": {p.name: {"sha256": file_sha256(p), "bytes": p.stat().st_size} for p in written},
    }
    mpath = out_dir / "manifest.json"
    mpath.write_text(canonical_json(manifest) + "\n", encoding="utf-8")
    json.loads(mpath.read_text(encoding="utf-8"))  # well-formed check
    return mpath


def zip_directory(directory: Path) -> bytes:
    """Zip the regular files of a directory (flat) into bytes, in sorted order."""
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(directory.iterdir()):
            if p.is_file():
                zf.write(p, p.name)
    return buf.getvalue()


def study_tables_zip(study: Study) -> bytes:
    """All study tables as CSV plus the metadata, zipped (clean exports for any BI tool)."""
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, df in study.tables.items():
            zf.writestr(f"{name}.csv", df.to_csv(index=False, lineterminator="\n"))
        zf.writestr("study_meta.json", json.dumps(study.meta, indent=2, sort_keys=True) + "\n")
    return buf.getvalue()
