"""A *study* bundles the dataset, the optimization scenarios and the simulation results.

``compute_study`` runs the existing engines (optimization and SimPy) and returns tidy tables;
``write_study`` / ``load_study`` persist them as Parquet + CSV so the app and the Power BI export
read results instead of recomputing. Nothing here invents numbers: every table comes from the
solver or the simulation, and the metadata records seeds, replications and configuration hashes.
All data is SYNTHETIC.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

import flowforge
from flowforge.analytics.financials import financials_table
from flowforge.core.config import (
    OptimizationConfig,
    SimulationConfig,
    load_optimization_config,
    load_plant_config,
    load_simulation_config,
)
from flowforge.core.provenance import config_hash
from flowforge.core.schemas import FlowForgeDataset, LayoutAssignment
from flowforge.data.export import export_dataset
from flowforge.data.generator import generate_dataset
from flowforge.data.ingestion import load_dataset, validate_all
from flowforge.optimization.scenario_manager import ScenarioSet, run_scenarios
from flowforge.optimization.transport import build_vehicle_distance_model, vehicle_distance
from flowforge.simulation.experiment import run_experiment
from flowforge.simulation.model import build_sim_inputs
from flowforge.slp.from_to import build_from_to

TABLES = (
    "scenarios",
    "layout_assignments",
    "geometry_issues",
    "flow_costs",
    "vehicle_distance",
    "offered_load",
    "simulation_replications",
    "simulation_summary",
    "simulation_paired",
    "financials",
)
META_NAME = "study_meta.json"
DATASET_DIR = "dataset"
REFERENCE_SCENARIO = "S0"


@dataclass(frozen=True)
class Study:
    dataset: FlowForgeDataset  # includes one layout per scenario
    tables: dict[str, pd.DataFrame]
    meta: dict[str, Any]

    @property
    def scenario_ids(self) -> tuple[str, ...]:
        return tuple(str(s) for s in self.tables["scenarios"]["scenario_id"])

    def layout_of(self, scenario_id: str) -> str:
        row = self.tables["scenarios"].set_index("scenario_id").loc[scenario_id]
        return str(row["layout_id"])

    @property
    def selected_scenario(self) -> str | None:
        sel = self.meta.get("selected_s3")
        return str(sel) if sel else None


def _scenario_table(sset: ScenarioSet, selected: str | None) -> pd.DataFrame:
    base = sset.get(REFERENCE_SCENARIO).breakdown.handling_cost_per_day
    rows = []
    for r in sset.results:
        b, s = r.breakdown, r.solver
        rows.append(
            {
                "scenario_id": r.scenario_id,
                "layout_id": r.layout_id,
                "description": r.description,
                "method": s.method,
                "status": s.status,
                "optimality_claim": s.optimality_claim,
                "verified_by_enumeration": s.verified_by_enumeration,
                "handling_cost_per_day": b.handling_cost_per_day,
                "relative_to_baseline": b.handling_cost_per_day / base,
                "saving_per_day": base - b.handling_cost_per_day,
                "relocated_departments": len(b.relocated_departments),
                "relocated_area_m2": r.relocated_area_m2,
                "relocated": " ".join(b.relocated_departments),
                "best_bound": s.best_bound,
                "gap": s.gap,
                "runtime_s": s.runtime_s,
                "solver_notes": s.notes,
                "geometry_issues": len(r.geometry_issues),
                "feasible": r.feasible,
                "selected": r.scenario_id == selected,
            }
        )
    return pd.DataFrame(rows)


def _flow_cost_table(ds: FlowForgeDataset, sset: ScenarioSet) -> pd.DataFrame:
    ft = build_from_to(ds)
    ids = ft.department_ids
    rows = []
    for r in sset.results:
        for i, a in enumerate(ids):
            for j, b in enumerate(ids):
                units = float(ft.units_per_day[i, j])
                if units <= 0:
                    continue
                dist = float(sset.model.distance_m[r.assignment[i], r.assignment[j]])
                rows.append(
                    {
                        "scenario_id": r.scenario_id,
                        "from_id": a,
                        "to_id": b,
                        "units_per_day": units,
                        "trips_per_day": float(ft.trips_per_day[i, j]),
                        "routed_distance_m": dist,
                        "handling_cost_per_day": float(ft.handling_cost_per_m_day[i, j]) * dist,
                    }
                )
    return pd.DataFrame(rows)


def compute_study(
    plant_config: Path,
    optimization_config: Path,
    simulation_config: Path,
    replications: int | None = None,
    progress: Callable[[str], None] | None = None,
) -> Study:
    """Run optimization (S0-S3) and the simulation of every scenario layout."""
    ds = generate_dataset(load_plant_config(plant_config))
    opt: OptimizationConfig = load_optimization_config(optimization_config)
    sim: SimulationConfig = load_simulation_config(simulation_config)
    return compute_study_from(ds, opt, sim, replications, progress)


def baseline_only(ds: FlowForgeDataset, baseline_layout_id: str = "L-S0") -> FlowForgeDataset:
    """The dataset with only its baseline layout (scenario layouts are recomputed)."""
    keep = tuple(a for a in ds.layouts if a.layout_id == baseline_layout_id)
    if not keep:
        raise ValueError(f"dataset has no baseline layout {baseline_layout_id}")
    return ds.model_copy(update={"layouts": keep})


def compute_study_from(
    ds: FlowForgeDataset,
    opt: OptimizationConfig,
    sim: SimulationConfig,
    replications: int | None = None,
    progress: Callable[[str], None] | None = None,
) -> Study:
    """Run optimization (S0-S3) and simulation for any valid dataset with a baseline layout."""
    say = progress or (lambda _msg: None)
    ds = baseline_only(ds)
    report = validate_all(ds)
    if report.errors:
        raise ValueError(
            "dataset validation failed: " + "; ".join(i.message for i in report.errors)
        )
    if replications is not None:
        sim = sim.model_copy(update={"replications": replications})

    say("Optimizing layouts (S0-S3)")
    sset = run_scenarios(ds, opt, verify=False)
    chosen = sset.selected_s3(opt.selected_relocation_budget)
    selected = chosen.scenario_id if chosen else None
    ds_all = sset.dataset_with_layouts(ds)

    say(f"Simulating {len(sset.results)} layouts x {sim.replications} replications")
    layouts = {r.scenario_id: r.layout_id for r in sset.results}
    out = run_experiment(ds_all, layouts, sim, REFERENCE_SCENARIO)

    vmodel, w = build_vehicle_distance_model(ds, sset.baseline_layout_id)
    vd_rows = []
    for r in sset.results:
        vd = vehicle_distance(vmodel, w, r.assignment)
        vd_rows.append(
            {
                "scenario_id": r.scenario_id,
                "loaded_m_per_day_planned": vd.loaded_m_per_day,
                "empty_m_per_day_estimated": vd.empty_m_per_day,
                "total_m_per_day_estimated": vd.total_m_per_day,
            }
        )

    slots = {s.slot_id: s for s in ds_all.slots}
    la = pd.DataFrame(
        [
            {
                "scenario_id": row.scenario_id,
                "layout_id": row.layout_id,
                "department_id": row.department_id,
                "slot_id": row.slot_id,
                "x_m": slots[row.slot_id].x_m,
                "y_m": slots[row.slot_id].y_m,
                "width_m": slots[row.slot_id].width_m,
                "height_m": slots[row.slot_id].height_m,
            }
            for r in sset.results
            for row in r.rows
        ]
    )
    issues = pd.DataFrame(
        [
            {
                "scenario_id": r.scenario_id,
                "code": i.code,
                "severity": i.severity.value,
                "message": i.message,
            }
            for r in sset.results
            for i in r.geometry_issues
        ],
        columns=["scenario_id", "code", "severity", "message"],
    )
    loads = pd.DataFrame(
        [
            {"scenario_id": sid, "department_id": d, "offered_load": v}
            for sid, per in out.offered_load.items()
            for d, v in per.items()
        ]
    )
    tables_scen = _scenario_table(sset, selected)
    tables = {
        "scenarios": tables_scen,
        "layout_assignments": la,
        "geometry_issues": issues,
        "flow_costs": _flow_cost_table(ds, sset),
        "vehicle_distance": pd.DataFrame(vd_rows),
        "offered_load": loads,
        "simulation_replications": out.replications,
        "simulation_summary": out.summary,
        "simulation_paired": out.paired,
        "financials": financials_table(ds, tables_scen),
    }
    meta: dict[str, Any] = {
        "dataset_id": ds.provenance.dataset_id,
        "schema_version": ds.provenance.schema_version,
        "is_synthetic": ds.provenance.is_synthetic,
        "dataset_seed": ds.provenance.random_seed,
        "dataset_config_hash": ds.provenance.config_hash,
        "model_version": flowforge.__version__,
        "reference_scenario": REFERENCE_SCENARIO,
        "selected_s3": selected,
        "optimization": opt.model_dump(mode="json"),
        "simulation": sim.model_dump(mode="json"),
        "working_hours_per_day": build_sim_inputs(ds_all, "L-S0", sim).working_hours_per_day,
        "horizon_h": build_sim_inputs(ds_all, "L-S0", sim).horizon_h,
        "distance_method": sset.distance_method,
        "baseline_layout_id": sset.baseline_layout_id,
        "generated_at": ds.provenance.generated_at,
    }
    meta["study_hash"] = config_hash({k: v for k, v in meta.items() if k != "study_hash"})
    return Study(ds_all, tables, meta)


def write_study(study: Study, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, df in study.tables.items():
        df.to_csv(out_dir / f"{name}.csv", index=False, lineterminator="\n")
        df.to_parquet(out_dir / f"{name}.parquet", index=False)
    export_dataset(study.dataset, out_dir / DATASET_DIR)  # the study carries its own dataset
    path = out_dir / META_NAME
    path.write_text(json.dumps(study.meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load_study(study_dir: Path, dataset_dir: Path | None = None) -> Study:
    """Load a study written by :func:`write_study`; the dataset is read from ``dataset_dir``."""
    meta_path = study_dir / META_NAME
    if not meta_path.exists():
        raise FileNotFoundError(f"no study in {study_dir} (missing {META_NAME})")
    meta: dict[str, Any] = json.loads(meta_path.read_text(encoding="utf-8"))
    tables = {}
    for name in TABLES:
        p = study_dir / f"{name}.parquet"
        if not p.exists():
            raise FileNotFoundError(f"study table missing: {p.name}")
        tables[name] = pd.read_parquet(p)
    own = study_dir / DATASET_DIR
    base_dir = dataset_dir or (
        own if own.exists() else study_dir.parents[1] / "synthetic" / str(meta["dataset_id"])
    )
    ds = load_dataset(base_dir)
    if ds.provenance.config_hash != meta["dataset_config_hash"]:
        raise ValueError(
            "dataset does not match the study (config hash differs); rebuild the study"
        )
    existing = {a.layout_id for a in ds.layouts}
    extra = tuple(
        LayoutAssignment(
            layout_id=str(r.layout_id),
            scenario_id=str(r.scenario_id),
            department_id=str(r.department_id),
            slot_id=str(r.slot_id),
        )
        for r in tables["layout_assignments"].itertuples()
        if str(r.layout_id) not in existing
    )
    return Study(ds.model_copy(update={"layouts": ds.layouts + extra}), tables, meta)
