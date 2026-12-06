# Decision log

| # | Date | Decision | Rationale |
|---|---|---|---|
| 1 | 2026-12-02 | Project license MIT, holder "FlowForge SLP contributors" | Blueprint requires a LICENSE; MIT is permissive and compatible with all dependencies. **Needs owner confirmation.** |
| 2 | 2026-12-02 | `requires-python = ">=3.12,<3.13"` | Prompt mandates Python 3.12; the machine also has 3.14/3.15 and ortools/pyarrow wheel availability is safest on 3.12. |
| 3 | 2026-12-02 | uv installed with `pip install --user uv` (`py -3.12 -m uv`) | uv was not on PATH. |
| 4 | 2026-12-02 | Plant fully described in `configs/plant.yaml`; generator is a pure function of config | Reproducibility and auditability. |
| 5 | 2026-12-02 | Timestamps come from config, not wall clock | Byte-identical exports. |
| 6 | 2026-12-02 | Department footprints may deviate up to 2% from nominal area | 160 m² of slack and a corridor leave no room for exact rectangles on a 19 m band grid. |
| 7 | 2026-12-02 | Baseline slots = baseline departments' footprints | Guarantees a feasible S0; reduces freedom for later optimization (see limitations #4). |
| 8 | 2026-12-02 | Flows are per product and edge, with fractional `trips_per_day` | Keeps flow conservation exactly checkable. |
| 9 | 2026-12-02 | Geometry feasibility checks live in `geometry`, composed with core checks in `data.ingestion.validate_all` | Keeps `core` free of sibling imports. |
| 10 | 2026-12-02 | `git init` done locally | Blueprint expects a repository. (Committed and pushed to a private GitHub repo on request.) |
| 11 | 2026-12-06 | CI actions pinned to `checkout@v7` and `setup-uv@v10.4.2` (exact; no floating major exists) | Node 20 deprecation warning. |
| 12 | 2026-12-06 | **Resolved (owner chose a larger plant):** new case FF-SLP-002 = FF-SLP-001 on an 80 x 40 m plant (3200 m2) with two empty spare slots (16.75 m south, 12.5 m north); FF-SLP-001 (2400 m2) is kept unchanged | FF-SLP-001 admits only 4 feasible assignments; extra slots do not fit inside 2400 m2 (slots already use 2227.75 of 2280 m2 usable). Departments, flows and REL are identical in both cases. FF-SLP-002 admits 1992 feasible assignments (exact count). Phase 3 should use FF-SLP-002; the 2400 m2 case remains the compact reference. |
| 13 | 2026-12-06 | SLP thresholds and REL weights live in `configs/slp.yaml` (`SlpConfig`); `OptimizationConfig.relationship_weights` kept unchanged | Preserve existing interface; to be reconciled in Phase 3. |
| 14 | 2026-12-06 | Flow-derived relationships use ids `FREL-*`, `source=flow_derived`, never X, never overwrite qualitative `REL-*` | Keep judgment and flow evidence separate (blueprint rule). |
| 15 | 2026-12-06 | `geometry.layout` added with read-only helpers; `slp` imports it | Distances/gaps shared by SLP and later optimization. |
| 16 | 2026-12-06 | Diagnostic costs use Manhattan centroid distance, labelled as approximation | Blueprint allows it only if explicitly labelled; routed distance is Phase 3. |

## Phase 3 decisions
- **Use FF-SLP-002 for optimization.** FF-SLP-001 has only 4 feasible assignments; input data was not changed to improve results.
- **S3 = 1..K relocations (K = 2).** With 0..K relocations the optimum is the baseline itself, so S3 would duplicate S0.
- **`OptimizationConfig` reworked.** Replaced the placeholder; `relationship_weights` removed (REL weights live in `slp.yaml`, a single source).
- **Normalization.** Handling and relocation divided by baseline handling over the horizon (`C0`); REL by `Pn`. Keeps terms dimensionless without hiding the currency trade-off.
- **Routing.** Corridor-rectangle Manhattan with portal nodes; unreachable is `inf`, never 0.
- **Exact verifier.** Exhaustive enumeration independently checks CP-SAT where feasible sets are small; CRAFT and CP-SAT share one `CostModel`.
- **Honest labels.** CRAFT is `local_optimum_only`; CP-SAT is `proven_optimal_scaled_model` only when status is OPTIMAL.

## Phase 4 decisions
- **Layout reaches the simulation only through routed transport distance** (same `RoutingNetwork` as the optimizer), so layout effects are not contaminated by other assumptions.
- **Working-hour time axis.** Nights are not simulated; `working_hours_per_day` converts demand/day into arrival rates.
- **Terminating simulation, warm-up 0.** Warm-up is supported but not justified by data; the base calendar has no steady state.
- **Random draws keyed by entity, not event order**, so common random numbers hold across layouts.
- **Input data unchanged despite overload.** D05/D06 are overloaded at 16 h/day. I reported it and added a declared 3-shift sensitivity calendar instead of editing demand or capacities.
- **Hard failures:** conservation and capacity checks raise errors rather than reporting results from an inconsistent run.
- **`SimulationConfig` extended** (calendar, variability, transport parameters, confidence level); loaded by `load_simulation_config`.

## Bottleneck and S4 decisions
- **What-if capacity is a dataset copy** (`simulation/whatif.py`, ids `WHATIF-*`); the generated data and committed CSVs are not changed. Extra machines copy the department's MTBF/MTTR.
- **Capacity target:** minimal added machines so offered load <= 85%; an arbitrary planning target, not derived from data.
- **S4 = uniform demand scaling** of products and flows together, with re-optimization and cross-evaluation of the nominal S2 layout (regret). Normalizers are recomputed per factor, so Z is only compared within a factor.
- **Demand range:** optimization over x0.5 to x1.5 (cheap); simulation only at x0.8, x1, x1.2 in both calendars (runtime).

## Data-only audit (supersedes earlier Phase 3-4 decisions)
- **Rule:** model parameters come from the dataset or are derived from it exactly; unsupported values are removed, not tuned (`docs/parameter-audit.md`). Added to `AGENTS.md`.
- **Objective** is relative handling cost per day; the weights alpha/beta/gamma, relocation price, cost horizon and S3 budget of 2 are gone. The REL and relocation terms remain in `CostModel` as optional, disabled extensions.
- **S3 selected: K3 (owner decision, 2026-12-06; `selected_relocation_budget: 3` in `configs/optimization.yaml`).** Relocates D05, D08, D09 (580 m2); handling cost 463.2/day (-35%), simulated -203.4/day with a significant lead-time reduction (-0.018 h). Chosen over K2 (cheaper to move but -18%) and S2 (-48% but 7 departments, 1580 m2). The data has no relocation price, so this is a stated preference, not a derived optimum.
- **Vehicle trips follow the flow data.** A batch move needs `ceil(batch / units_per_trip)` trips (HOUSING/CONTROL: 2). Empty legs are estimated in closed form from the flows and optimized in metres as S5/S5-K3 (`docs/transport-study.md`); no price per empty metre exists, so the S3 objective stays loaded handling cost. K3 is also best for total vehicle metres, so the choice stands. Cost sensitivity (S4-cost) uses the declared unit-cost ranges; S2 and K3 are optimal in all eight scenarios.
- **Dispatch and waiting points are options; default nearest/stay.** `nearest` dispatch and `home` parking (p-median waiting points from the flows) are implemented; the study (`docs/dispatch-study.md`) finds nearest/stay best and waiting points harmful, so the default is nearest/stay (switched on request; earlier first-idle results are reproducible with `SimOptions(dispatch="first_idle")`).
- **S3 is the relocation/cost frontier** (best layout for each number of allowed moves) instead of one arbitrary budget.
- **`OptimizationConfig`** keeps only technical fields (seed, solver time limit, integer scale). **`SimulationConfig`** keeps protocol fields; calendar and horizon are derived from the plant (overrides allowed).
- **Simulation** has no process variability or rework cap by default (`SimOptions` enables them for what-if/verification only). Transport time derives from the transporter speed, load/unload time and per-vehicle MTBF/MTTR stored in the dataset (schema 1.2.0, one resource per vehicle; empty legs are routed from the last drop-off, dispatch is first idle vehicle; the fields are optional, and a dataset without them gives zero-time moves; version 1.0.0 files are rejected by the strict schema check and must be regenerated). Rework is geometric from the data rate.
- **Bottleneck what-if** uses a capacity ladder with the stability condition (offered load < 1) instead of an 85% target; the 3-shift calendar was removed.
- **S4** uses the family demand ranges declared in the data instead of a grid of factors.
- Earlier entries above that mention weights, the 85% target, the 3-shift calendar or demand factors describe the superseded design.

## Phase 5 decisions (app, analytics, BI)
- **The UI holds no engine.** Pages call `flowforge.analytics` / `reporting`; the optimization and simulation run in `scripts/build_study.py` or from the Data Manager run form (`analytics/runs.py`, validated `RunSettings`, deterministic folder per dataset hash and settings) and the app reads the stored study (Parquet + CSV + `study_meta.json`, dataset config hash verified on load).
- **Study bundle as the contract** between app and Power BI; the star schema is derived from it with primary/foreign key checks and a SHA-256 manifest.
- **DuckDB** serves the SQL view with external access disabled and a single read-only SELECT/WITH allowed.
- **Brand:** the app follows SA Design System 2.0 (`assets/brand/tokens.json`, read by `load_theme`, WCAG 4.5:1 checked). Fonts are a local stack (IBM Plex / Newsreader with system fallbacks, no remote requests). `.streamlit/config.toml` carries two derived tints (sidebar) not in the tokens.
- **Fictitious prices in the dataset (schema 1.3.0):** `Department.relocation_cost` (USD, area x rate by process type) and `PlantSpec.relocation_project_cost` (25,000 USD) are dataset values, authorised by the author and labelled fictitious. Investment = moved-department costs + project cost; saving/yr = saving/day x working days/month x 12; simple undiscounted payback.
- **Dispatch beyond nearest vehicle:** a nearest-pickup queue rule (`SimOptions.queue`) was tested; it cuts empty distance by 0.3-0.5 % with no change in lead time or throughput (about 9-10 % of trips wait, mean wait 0.001 h). Default stays nearest/stay + FIFO (`docs/dispatch-study.md`).
- Scenario comparison is limited to 4 scenarios for readability.
