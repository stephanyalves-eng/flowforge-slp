"""Reusable widgets: layout plan with text alternative and data table, notices."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from flowforge.analytics.study import Study
from flowforge.geometry.constraints import check_layout
from flowforge.geometry.layout import layout_slots
from flowforge.ui.charts import departments_in_messages, layout_alt_text, layout_figure


def scenario_flows(study: Study, scenario_id: str) -> pd.DataFrame:
    fc = study.tables["flow_costs"]
    sub = fc[fc["scenario_id"] == scenario_id]
    return sub.groupby(["from_id", "to_id"], as_index=False).agg({"units_per_day": "sum"})


def layout_issues(study: Study, scenario_id: str) -> list[str]:
    layout_id = study.layout_of(scenario_id)
    base = str(study.meta["baseline_layout_id"])
    return [i.message for i in check_layout(study.dataset, layout_id, base)]


def show_layout(
    study: Study,
    scenario_id: str,
    *,
    show_flows: bool = True,
    key: str,
    compare_to_baseline: bool = True,
    height: int = 520,
) -> None:
    """Plan of a scenario's layout with violations outlined, a text summary and the data."""
    layout_id = study.layout_of(scenario_id)
    base = str(study.meta["baseline_layout_id"]) if compare_to_baseline else None
    issues = layout_issues(study, scenario_id)
    bad = departments_in_messages(issues)
    flows = scenario_flows(study, scenario_id) if show_flows else None
    fig = layout_figure(
        study.dataset,
        layout_id,
        baseline_layout_id=base,
        flows=flows,
        violations=bad,
        title=f"Scenario {scenario_id}"
        if height < 500
        else f"Scenario {scenario_id} (layout {layout_id})",
        height=height,
    )
    st.plotly_chart(fig, width="stretch", key=f"plan-{key}")
    st.caption(layout_alt_text(study.dataset, layout_id, base, bad))
    if issues:
        for msg in issues:
            st.error(msg)
    else:
        st.success("Layout satisfies the checked geometric constraints.")
    with st.expander("Plan as a table (text alternative)"):
        placed = layout_slots(study.dataset, layout_id)
        base_slots = layout_slots(study.dataset, base) if base else {}
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "department": d,
                        "slot": s.slot_id,
                        "x_m": s.x_m,
                        "y_m": s.y_m,
                        "width_m": s.width_m,
                        "height_m": s.height_m,
                        "moved": bool(base_slots) and base_slots[d].slot_id != s.slot_id,
                    }
                    for d, s in sorted(placed.items())
                ]
            ),
            width="stretch",
            hide_index=True,
        )
