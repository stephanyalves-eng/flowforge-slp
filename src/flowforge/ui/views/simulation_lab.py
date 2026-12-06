"""Simulation Lab: results with uncertainty, load and utilization, paired differences."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from flowforge.analytics.kpis import KPI_DEFINITIONS, SIM_KPIS, paired_vs_reference
from flowforge.simulation.experiment import metric_unit
from flowforge.ui.charts import ci_figure, paired_figure, utilization_figure
from flowforge.ui.state import require_study, setup_page


def department_table(study_tables: dict[str, pd.DataFrame], scenario: str) -> pd.DataFrame:
    load = study_tables["offered_load"]
    load = load[load["scenario_id"] == scenario][["department_id", "offered_load"]]
    s = study_tables["simulation_summary"]
    s = s[s["scenario_id"] == scenario]
    util = s[s["metric"].str.startswith("machine_utilization_")].copy()
    util["department_id"] = util["metric"].str.removeprefix("machine_utilization_")
    queue = s[s["metric"].str.startswith("queue_wait_h_mean_")].copy()
    queue["department_id"] = queue["metric"].str.removeprefix("queue_wait_h_mean_")
    out = load.merge(
        util[["department_id", "mean"]].rename(columns={"mean": "machine_utilization"}),
        on="department_id",
    ).merge(
        queue[["department_id", "mean"]].rename(columns={"mean": "queue_wait_h"}),
        on="department_id",
    )
    return out.sort_values("department_id").reset_index(drop=True)


def render() -> None:
    setup_page("Simulation Lab")
    study = require_study()
    sim, meta, t = study.meta["simulation"], study.meta, study.tables
    reps = t["simulation_replications"]
    st.caption(
        f"SimPy discrete-event simulation: {sim['replications']} independent replications per "
        f"scenario, base seed {sim['base_seed']}, common random numbers "
        f"{'on' if sim['common_random_numbers'] else 'off'}, {float(sim['confidence_level']):.0%} "
        f"t-intervals; {meta['working_hours_per_day']:g} working h/day, horizon "
        f"{meta['horizon_h']:g} h, warm-up {sim['warmup_h']:g} h."
    )
    if int(sim["replications"]) < 10:
        st.warning(
            f"Only {sim['replications']} replications: intervals are wide. Rebuild the study with "
            "more replications for tighter estimates."
        )
    ref = str(meta["reference_scenario"])
    loads = t["offered_load"]
    over = loads[(loads["scenario_id"] == ref) & (loads["offered_load"] >= 1.0)]
    if len(over):
        st.warning(
            "Overloaded departments (offered load >= 1): "
            + ", ".join(f"{r.department_id} ({r.offered_load:.2f})" for r in over.itertuples())
            + ". Their queues grow over the whole horizon, so lead time, WIP and backlog are "
            "horizon-dependent and do not describe a steady state."
        )
    names = {k.kpi_id: k.name for k in KPI_DEFINITIONS}
    metric = st.selectbox("Metric", list(SIM_KPIS), format_func=lambda m: names.get(m, m))
    summary = t["simulation_summary"]
    st.plotly_chart(ci_figure(summary, metric, metric_unit(metric)), width="stretch", key="sim-ci")
    with st.expander("Values as a table (text alternative)"):
        st.dataframe(
            summary[summary["metric"] == metric].drop(columns=["metric"]),
            width="stretch",
            hide_index=True,
        )
    others = [s for s in study.scenario_ids if s != ref]
    paired = paired_vs_reference(study, ref, others)
    st.subheader(f"Paired differences vs {ref} (same seeds)")
    st.plotly_chart(paired_figure(paired, metric), width="stretch", key="sim-paired")
    st.dataframe(paired[paired["metric"] == metric], width="stretch", hide_index=True)
    st.subheader("Departments")
    scenario = st.selectbox("Scenario", list(study.scenario_ids), key="lab-scenario")
    dept = department_table(t, scenario)
    st.plotly_chart(utilization_figure(dept), width="stretch", key="sim-util")
    st.dataframe(dept, width="stretch", hide_index=True)
    st.caption(f"{len(reps)} replication rows stored; seeds are recorded in the study tables.")
