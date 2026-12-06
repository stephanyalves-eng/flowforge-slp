"""Markdown report of a study. Every number is read from the study tables; nothing is invented."""

from __future__ import annotations

import pandas as pd

from flowforge.analytics.kpis import paired_vs_reference
from flowforge.analytics.study import Study

DISCLAIMER = (
    "> **SYNTHETIC (fictitious) data.** Nothing here is a measurement of a real plant. "
    "Optimality claims apply only to the stated model; simulation results carry confidence "
    "intervals over independent replications."
)


def _md_table(df: pd.DataFrame, floatfmt: str = ",.2f") -> str:
    head = "| " + " | ".join(str(c) for c in df.columns) + " |"
    sep = "|" + "|".join("---" for _ in df.columns) + "|"
    rows = []
    for rec in df.to_dict("records"):
        cells = []
        for v in rec.values():
            if isinstance(v, float):
                cells.append(f"{v:{floatfmt}}" if v == v else "n/a")
            else:
                cells.append(str(v))
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join([head, sep, *rows])


def build_report(study: Study) -> str:
    m, t = study.meta, study.tables
    sim = m["simulation"]
    sc = t["scenarios"]
    lines = [
        f"# FlowForge SLP report: {m['dataset_id']}",
        "",
        DISCLAIMER,
        "",
        f"- Study hash: `{m['study_hash']}`; model version {m['model_version']}; schema "
        f"{m['schema_version']}.",
        f"- Distance method: `{m['distance_method']}` (corridor-routed).",
        f"- Simulation: {sim['replications']} replications, base seed {sim['base_seed']}, "
        f"common random numbers {'on' if sim['common_random_numbers'] else 'off'}, "
        f"{float(sim['confidence_level']):.0%} t-intervals; {m['working_hours_per_day']:g} "
        f"working h/day, horizon {m['horizon_h']:g} h.",
        f"- Selected S3 point (owner decision): {m.get('selected_s3') or 'none'}.",
        "",
        "## Layout scenarios (planned handling cost)",
        "",
        _md_table(
            sc[
                [
                    "scenario_id",
                    "method",
                    "status",
                    "optimality_claim",
                    "handling_cost_per_day",
                    "relative_to_baseline",
                    "relocated_departments",
                    "relocated_area_m2",
                    "relocated",
                ]
            ]
        ),
        "",
        "## Investment and payback (fictitious prices)",
        "",
        _md_table(t["financials"]) if len(t["financials"]) else "No relocation prices in the data.",
        "",
        "Payback is investment divided by the planned saving per year (working days per month "
        "x 12); undiscounted and without demand growth.",
        "",
        "Claims: `proven_optimal_scaled_model` holds for the stated CP-SAT model only; CRAFT is "
        "a local optimum, never a global one.",
        "",
        "## Simulation results (mean and interval)",
        "",
    ]
    s = t["simulation_summary"]
    keys = [
        "throughput_units_per_day",
        "lead_time_h_mean",
        "queue_time_h_mean",
        "wip_units_mean",
        "transporter_utilization",
        "loaded_distance_m_per_day",
        "empty_distance_m_per_day",
        "handling_cost_per_day",
    ]
    rows = []
    for sid in study.scenario_ids:
        rec: dict[str, object] = {"scenario": sid}
        for k in keys:
            r = s[(s["scenario_id"] == sid) & (s["metric"] == k)]
            if len(r):
                x = r.iloc[0]
                rec[k] = f"{x['mean']:,.3f} [{x['ci_low']:,.3f}, {x['ci_high']:,.3f}]"
        rows.append(rec)
    lines += [_md_table(pd.DataFrame(rows)), ""]
    over = t["offered_load"]
    over = over[(over["scenario_id"] == m["reference_scenario"]) & (over["offered_load"] >= 1.0)]
    if len(over):
        names = ", ".join(f"{r.department_id} ({r.offered_load:.2f})" for r in over.itertuples())
        lines += [
            f"**Overloaded departments (offered load >= 1): {names}.** Queues there grow for "
            "the whole horizon; lead time, WIP and backlog depend on the horizon and do not "
            "describe a steady state.",
            "",
        ]
    others = [x for x in study.scenario_ids if x != m["reference_scenario"]]
    pd_ = paired_vs_reference(study, str(m["reference_scenario"]), others)
    sig = pd_[pd_["ci_excludes_zero"]][["scenario_id", "metric", "mean_diff", "ci_low", "ci_high"]]
    lines += [
        f"## Paired differences vs {m['reference_scenario']} (interval excludes 0)",
        "",
        _md_table(sig, ",.3f") if len(sig) else "No difference is distinguishable from 0.",
        "",
        "## Limitations",
        "",
        "See `docs/limitations.md`: synthetic data; transporter speed, load/unload and failure "
        "values are fictitious dataset inputs; the data has no relocation price, so the S3 choice "
        "is a stated preference; the plant is overloaded at the departments listed above.",
    ]
    return "\n".join(lines) + "\n"
