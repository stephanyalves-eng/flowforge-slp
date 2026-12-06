"""KPI definitions and the scenario KPI table (planned optimization + simulated with uncertainty).

Every KPI has a unit, a definition and its source, so the app, the reports and the Power BI
specification share one vocabulary. Simulated KPIs carry the confidence interval of the study.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from flowforge.analytics.study import Study


@dataclass(frozen=True)
class KpiDefinition:
    kpi_id: str
    name: str
    unit: str
    definition: str
    source: str  # "optimization" | "simulation" | "estimate"
    higher_is_better: bool | None  # None: neither direction is "better" on its own


KPI_DEFINITIONS: tuple[KpiDefinition, ...] = (
    KpiDefinition(
        "handling_cost_planned",
        "Planned handling cost",
        "currency/day",
        "Sum over flows of units/day x cost per unit-metre x routed distance of the layout "
        "(objective of the optimization).",
        "optimization",
        False,
    ),
    KpiDefinition(
        "relative_to_baseline",
        "Cost relative to baseline",
        "ratio",
        "Planned handling cost of the scenario divided by that of the baseline layout S0.",
        "optimization",
        False,
    ),
    KpiDefinition(
        "relocated_departments",
        "Relocated departments",
        "count",
        "Departments whose slot differs from the baseline layout.",
        "optimization",
        False,
    ),
    KpiDefinition(
        "relocated_area_m2",
        "Relocated area",
        "m2",
        "Sum of the nominal area of the relocated departments (disruption proxy; prices are in the "
        "financial KPIs).",
        "optimization",
        False,
    ),
    KpiDefinition(
        "throughput_units_per_day",
        "Throughput",
        "units/day",
        "Completed units per working day inside the observation window.",
        "simulation",
        True,
    ),
    KpiDefinition(
        "lead_time_h_mean",
        "Mean lead time",
        "h",
        "Mean time from batch arrival to completion (completed batches only).",
        "simulation",
        False,
    ),
    KpiDefinition(
        "transit_time_h_mean",
        "Mean transit time per batch",
        "h",
        "Mean time a batch spends moving between departments (vehicle wait plus travel); the part "
        "of lead time that the layout controls.",
        "simulation",
        False,
    ),
    KpiDefinition(
        "queue_time_h_mean",
        "Mean queue time",
        "h",
        "Mean time a batch waits for machines and operators over its whole routing.",
        "simulation",
        False,
    ),
    KpiDefinition(
        "wip_units_mean",
        "Mean work in process",
        "units",
        "Time-average number of units in the plant.",
        "simulation",
        False,
    ),
    KpiDefinition(
        "batches_in_system_end",
        "Backlog at horizon",
        "batches",
        "Batches still in the system when the simulation ends.",
        "simulation",
        False,
    ),
    KpiDefinition(
        "transporter_utilization",
        "Transporter utilization",
        "fraction",
        "Busy time of the vehicles (empty + loaded + load/unload) over fleet time.",
        "simulation",
        None,
    ),
    KpiDefinition(
        "loaded_distance_m_per_day",
        "Loaded distance",
        "m/day",
        "Metres driven with a load per working day (trips x routed distance).",
        "simulation",
        False,
    ),
    KpiDefinition(
        "empty_distance_m_per_day",
        "Empty distance",
        "m/day",
        "Metres driven empty to reach pickups per working day.",
        "simulation",
        False,
    ),
    KpiDefinition(
        "handling_cost_per_day",
        "Simulated handling cost",
        "currency/day",
        "Handling cost of the moves actually made in the simulation (batches stuck in queues do "
        "not travel, so it can be below the planned cost).",
        "simulation",
        False,
    ),
    KpiDefinition(
        "investment",
        "Relocation investment",
        "currency",
        "One-off cost: relocation cost of every moved department plus the plant's relocation "
        "project cost (dataset values, fictitious).",
        "financial",
        False,
    ),
    KpiDefinition(
        "saving_per_year",
        "Planned saving per year",
        "currency/year",
        "Planned handling-cost saving versus S0 per day x working days per year "
        "(working days per month x 12).",
        "financial",
        True,
    ),
    KpiDefinition(
        "payback_years",
        "Simple payback",
        "years",
        "Investment divided by planned saving per year; undefined when there is no saving. "
        "Undiscounted, no demand growth.",
        "financial",
        False,
    ),
    KpiDefinition(
        "empty_m_per_day_estimated",
        "Estimated empty distance",
        "m/day",
        "Closed-form estimate from the flows (docs/transport-study.md); exact only under its "
        "independence assumption.",
        "estimate",
        False,
    ),
)

SIM_KPIS = tuple(k.kpi_id for k in KPI_DEFINITIONS if k.source == "simulation")


def kpi_definitions_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "kpi_id": k.kpi_id,
                "name": k.name,
                "unit": k.unit,
                "definition": k.definition,
                "source": k.source,
                "higher_is_better": k.higher_is_better,
            }
            for k in KPI_DEFINITIONS
        ]
    )


def simulated_kpis(study: Study, scenarios: list[str] | None = None) -> pd.DataFrame:
    """Long table: scenario, kpi, mean, ci_low, ci_high, n (simulation summary of the study)."""
    s = study.tables["simulation_summary"]
    s = s[s["metric"].isin(SIM_KPIS)]
    if scenarios is not None:
        s = s[s["scenario_id"].isin(scenarios)]
    return s[["scenario_id", "metric", "mean", "ci_low", "ci_high", "n"]].rename(
        columns={"metric": "kpi_id"}
    )


def scenario_kpi_table(study: Study, scenarios: list[str] | None = None) -> pd.DataFrame:
    """One row per scenario: planned KPIs, estimates and the simulated means (wide)."""
    sc = study.tables["scenarios"]
    cols = [
        "scenario_id",
        "handling_cost_per_day",
        "relative_to_baseline",
        "relocated_departments",
        "relocated_area_m2",
    ]
    out = sc[cols].rename(columns={"handling_cost_per_day": "handling_cost_planned"})
    out = out.merge(
        study.tables["vehicle_distance"][["scenario_id", "empty_m_per_day_estimated"]],
        on="scenario_id",
        how="left",
    )
    fin = study.tables["financials"]
    if len(fin):
        out = out.merge(
            fin[["scenario_id", "investment", "saving_per_year", "payback_years"]],
            on="scenario_id",
            how="left",
        )
    sim = simulated_kpis(study).pivot(index="scenario_id", columns="kpi_id", values="mean")
    out = out.merge(sim.reset_index(), on="scenario_id", how="left")
    if scenarios is not None:
        out = out[out["scenario_id"].isin(scenarios)]
    return out.reset_index(drop=True)


def paired_vs_reference(study: Study, reference: str, scenarios: list[str]) -> pd.DataFrame:
    """Paired replication differences ``scenario - reference`` (same seeds) with intervals."""
    from flowforge.simulation.experiment import paired_differences

    reps = study.tables["simulation_replications"]
    level = float(study.meta["simulation"]["confidence_level"])
    keep = reps[reps["scenario_id"].isin({reference, *scenarios})]
    paired = paired_differences(keep, list(SIM_KPIS), reference, level)
    return paired[paired["scenario_id"].isin(scenarios)].reset_index(drop=True)
