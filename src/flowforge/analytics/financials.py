"""Investment and payback per scenario, from dataset values only (fictitious USD).

Investment = sum of the relocation cost of every moved department + the plant's one-off relocation
project cost (when at least one department moves). Saving = planned handling-cost difference
versus the baseline per working day; a year has ``working_days_per_month x 12`` working days.
Nothing here is a forecast: handling cost is a relative planning figure and prices are assumptions.
"""

from __future__ import annotations

import math

import pandas as pd

from flowforge.core.schemas import FlowForgeDataset

MONTHS_PER_YEAR = 12  # calendar fact, not a modelling choice

COLUMNS = [
    "scenario_id",
    "departments_moved",
    "department_cost",
    "project_cost",
    "investment",
    "saving_per_day",
    "saving_per_year",
    "payback_years",
    "payback_months",
]


def financials_table(ds: FlowForgeDataset, scenarios: pd.DataFrame) -> pd.DataFrame:
    """One row per scenario; empty (typed) frame when the dataset carries no relocation prices."""
    cost = {d.department_id: d.relocation_cost for d in ds.departments}
    if any(v is None for v in cost.values()) or ds.plant.relocation_project_cost is None:
        return pd.DataFrame(columns=COLUMNS)
    project = float(ds.plant.relocation_project_cost)
    days_per_year = ds.plant.working_days_per_month * MONTHS_PER_YEAR
    rows = []
    for r in scenarios.to_dict("records"):
        moved = [d for d in str(r["relocated"]).split() if d]
        dept_cost = float(sum(cost[d] or 0.0 for d in moved))
        invest = dept_cost + (project if moved else 0.0)
        per_day = float(r["saving_per_day"])
        per_year = per_day * days_per_year
        if not moved:
            payback = 0.0
        elif per_year > 0:
            payback = invest / per_year
        else:
            payback = math.nan  # no saving: the investment is never recovered
        rows.append(
            {
                "scenario_id": r["scenario_id"],
                "departments_moved": len(moved),
                "department_cost": dept_cost,
                "project_cost": project if moved else 0.0,
                "investment": invest,
                "saving_per_day": per_day,
                "saving_per_year": per_year,
                "payback_years": payback,
                "payback_months": payback * 12 if payback == payback else math.nan,
            }
        )
    return pd.DataFrame(rows, columns=COLUMNS)
