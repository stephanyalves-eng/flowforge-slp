# Power BI specification (FlowForge SLP)

> All data is **SYNTHETIC (fictitious)**. Nothing here measures a real plant. Every export carries
> `is_synthetic = true` (table `meta`, file `manifest.json`); show it in the report header.

Build the files with:

```powershell
py -3.12 -m uv run python scripts/build_study.py
py -3.12 -m uv run python scripts/export_dashboard.py
```

The export (`dashboards/exports/ff-slp-002/`) has one CSV and one Parquet file per table, a
`data_dictionary.csv` and `manifest.json` (SHA-256 of every file). Load the Parquet files (typed)
or the CSVs (UTF-8, `\n`, dot decimal). The Power BI file itself (`.pbix`) is not part of the
repository; it is built by hand from this specification.

## Star schema

Dimensions (one row per key): `dim_scenario` (S0, S1, S2, S3-K*), `dim_department`, `dim_product`,
`dim_slot`, `dim_kpi`, `dim_sim_metric` (metric, unit, department, base metric). Facts:

| Fact | Grain | Key | Main measures |
|---|---|---|---|
| `fact_scenario_result` | scenario | scenario_id | handling_cost_per_day, relative_to_baseline, saving_per_day, relocated_area_m2, gap, feasible |
| `fact_layout_assignment` | scenario x department | scenario_id, department_id | slot_id |
| `fact_flow_cost` | scenario x flow edge | scenario_id, from_id, to_id | units_per_day, trips_per_day, routed_distance_m, handling_cost_per_day |
| `fact_simulation_summary` | scenario x metric | scenario_id, metric | n, mean, sd, ci_low, ci_high, rel_half_width |
| `fact_simulation_replication` | scenario x replication x metric | scenario_id, replication, metric | value, seed |
| `fact_simulation_paired` | scenario x reference x metric | scenario_id, reference, metric | mean_diff, ci_low, ci_high, ci_excludes_zero |
| `fact_vehicle_distance` | scenario | scenario_id | loaded/empty/total metres per day (empty = closed-form estimate) |
| `fact_offered_load` | scenario x department | scenario_id, department_id | offered_load |
| `fact_geometry_issue` | scenario x issue | scenario_id, code, message | severity (empty when all layouts are feasible) |
| `meta` | study | study_hash | dataset id, versions, replications, confidence level, CRN, selected S3, disclaimer |

### Relationships (all many-to-one, single direction, dimension filters fact)

- `fact_*[scenario_id]` -> `dim_scenario[scenario_id]`
- `fact_layout_assignment[department_id]`, `fact_offered_load[department_id]`,
  `fact_flow_cost[from_id]` and `[to_id]` -> `dim_department[department_id]`
  (`to_id` is an inactive relationship; use `USERELATIONSHIP` for destination views)
- `fact_layout_assignment[slot_id]` -> `dim_slot[slot_id]`
- `fact_simulation_*[metric]` -> `dim_sim_metric[metric]`
- Mark `dim_kpi` as a disconnected reference table (definitions, units, direction).

The export runs primary and foreign key checks (`check_star_schema`) and refuses to write when one
fails. `fact_simulation_replication` has about 12 700 rows; import it only for the box plots.

## KPI definitions

Defined in `src/flowforge/analytics/kpis.py` and exported as `dim_kpi`.

| KPI | Unit | Source | Meaning |
|---|---|---|---|
| handling_cost_planned | currency/day | optimization | flows x unit cost x routed distance (relative, not accounting cost) |
| relative_to_baseline | ratio | optimization | planned cost divided by S0 |
| relocated_departments / relocated_area_m2 | count / m2 | optimization | moves versus S0 |
| throughput_units_per_day | units/day | simulation | finished units per working day |
| lead_time_h_mean | h | simulation | mean time in system of finished batches |
| queue_time_h_mean | h | simulation | mean wait at machines |
| transit_time_h_mean | h | simulation | mean time per batch spent moving between departments (vehicle wait plus travel); the layout-dependent part of lead time |
| wip_units_mean / batches_in_system_end | units / batches | simulation | work in process, backlog at the horizon |
| transporter_utilization | fraction | simulation | busy share of vehicle time |
| loaded_distance_m_per_day / empty_distance_m_per_day | m/day | simulation | vehicle metres loaded and empty |
| handling_cost_per_day | currency/day | simulation | cost of the simulated loaded moves |
| empty_m_per_day_estimated | m/day | estimate | closed-form empty metres (overestimates about 28% versus nearest dispatch; ranks layouts correctly) |

## Suggested DAX measures

```DAX
Selected Scenario = SELECTEDVALUE ( dim_scenario[scenario_id], "S0" )

Planned Cost per Day =
    SUM ( fact_scenario_result[handling_cost_per_day] )

Saving vs Baseline % =
    VAR base =
        CALCULATE ( [Planned Cost per Day], dim_scenario[scenario_id] = "S0" )
    RETURN DIVIDE ( base - [Planned Cost per Day], base )

Relocated Area m2 = SUM ( fact_scenario_result[relocated_area_m2] )

Sim Mean =
    CALCULATE ( SUM ( fact_simulation_summary[mean] ), dim_sim_metric[metric] = SELECTEDVALUE ( dim_sim_metric[metric] ) )

Sim CI Low = SUM ( fact_simulation_summary[ci_low] )
Sim CI High = SUM ( fact_simulation_summary[ci_high] )

Lead Time h =
    CALCULATE ( SUM ( fact_simulation_summary[mean] ), dim_sim_metric[metric] = "lead_time_h_mean" )

Paired Diff Significant =
    IF ( SELECTMAX ( fact_simulation_paired[ci_excludes_zero] ) , "CI excludes 0", "CI includes 0" )

Flow Cost by Destination =
    CALCULATE ( SUM ( fact_flow_cost[handling_cost_per_day] ),
                USERELATIONSHIP ( fact_flow_cost[to_id], dim_department[department_id] ) )

Is Synthetic = IF ( MAX ( meta[is_synthetic] ), "SYNTHETIC DATA", "" )
```

Notes: sum a single-row-per-scenario measure only after a scenario filter; `SUM` over
`fact_simulation_summary` is valid only with one metric selected. Replace `SELECTMAX` by
`MAX ( fact_simulation_paired[ci_excludes_zero] )` when your DAX engine lacks it.

## Report layout guide

Use the neutral palette (Okabe-Ito) unless brand tokens are supplied (`assets/brand/README.md`).
Contrast at least 4.5:1, never colour alone (use labels or dashes), alt text on every visual,
tab order left to right and top to bottom. Slicer on every page: Scenario (max 4 selected).

1. **Executive Overview**: cards for selected scenario, planned cost per day, saving versus S0,
   relocated area; bar of planned cost by scenario; callout "synthetic data".
2. **Material Flow**: from-to matrix (matrix visual: from_id x to_id, units_per_day), top flows by
   handling cost, routed distance by flow.
3. **Layout Performance**: relocation/cost frontier (scatter: relocated area vs cost), table of
   moved departments per scenario, optimality status and claim, gap.
4. **Simulation Results**: mean with CI per scenario (error bars), paired differences vs S0
   (flag when CI includes 0), offered load by department (highlight >= 1), replications box plot.
5. **Financial Impact**: planned handling cost and saving per day versus S0, investment (moved
   departments + project cost), saving per year and simple payback from `fact_financials`
   (fictitious prices, schema 1.3.0). Show the empty-metre estimate as a metres KPI, not money.
   The generated report is in `dashboards/powerbi` (see its README).
6. **Methodology & Data**: study hash, dataset id and schema version, replications, confidence
   level, CRN, model assumptions, limits (`docs/limitations.md`), data dictionary table, disclaimer.

## Refresh and checks

Re-run `build_study.py` and `export_dashboard.py`, then compare `manifest.json` hashes with the
loaded files. A changed `study_hash` means the results changed; do not mix tables from two studies.
