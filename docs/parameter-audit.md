# Parameter audit: what comes from the data and what was removed

All data in this project is fictitious (synthetic). The rule applied here: **a model parameter must
come from the dataset (or be derived from it exactly). A value that nothing in the data supports is
removed, not tuned.** A convention that carries no modelling assumption (a confidence level, a solver
safety limit) is kept and labelled as such.

## Verified source of each parameter

| Parameter | Earlier value | Source in the data | Decision |
|---|---|---|---|
| Demand, batch size, routings, process and setup times, rework rates | dataset | dataset tables | used as is |
| MTBF / MTTR, machine, operator and transporter capacity | dataset | `resources` | used as is |
| Shifts per day, shift hours, working days per month | 2 x 8 h, 20 days | `plant` | **used to derive** working h/day (16) and horizon (320 h); the old config copies were removed |
| Handling cost per unit-metre, flows, hard separations | dataset | `flows`, `relationships` | used as is |
| Family demand ranges | generator config | `demand_per_day_range` | **used for S4**; no invented factors |
| Objective weights alpha, beta, gamma | 1, 1, 1 | none | **removed**; objective is relative handling cost only |
| Numeric REL weights (A = 16 ... X = -16) | `slp.yaml` | none (data has only the A/E/I/O/U/X letters) | **out of the objective**; REL reported as a qualitative diagnostic |
| Relocation price per m2 | 150 | none | **removed**; disruption = number of departments and floor area moved |
| Cost horizon | 240 days | none | **removed**; costs are per day |
| Relocation budget of S3 | 2 | none | **removed**; the full frontier is reported. `selected_relocation_budget: 3` is the owner's decision (S3-K3), recorded as such, not a model parameter |
| CRAFT iteration cap | 100 | none | **removed**; runs to the local optimum |
| Process time variability (CV) | 0.2 | none (the data has point values) | **removed**; process times are deterministic. Optional what-if only (`SimOptions`) |
| Transport speed, load/unload time | 1 m/s, 1 min (script constants) | **now in the dataset** (schema 1.1.0): transporter `speed_m_s` 1.5, `load_unload_min` 1.0 (fictitious values) | **moved into the data**; the simulation reads them from the transporter resource. `SimOptions` may override for what-if |
| Empty return of the vehicle | 1.0 (same distance) | **derived**: empty leg = routed distance from the vehicle's last drop-off to the next pickup | replaces the old factor; no constant left |
| Transporter MTBF/MTTR | none | **now in the dataset** (schema 1.2.0), per vehicle, fictitious ranges 200-400 h / 0.5-2 h | used as is |
| Vehicle trips per batch move | 1 | **derived**: `ceil(batch size / flow units_per_trip)` | corrected; the flow data defines the trip capacity |
| Empty-leg weights in the transport study | none | **derived**: `in_j * out_a / T` from the flows | no parameter |
| Dispatch rule, parking | none | structural options: nearest (default) / first idle; stay / waiting points (p-median from the flows) | documented; not data values; all compared in `docs/dispatch-study.md` |
| Rework attempt cap | 3 | none | **removed**; rework is geometric with the data rate (needs rate < 1) |
| 3-shift sensitivity calendar | 24 h/day | none | **removed** |
| Capacity target "offered load <= 85%" | 0.85 | none | **replaced** by the stability condition offered load < 1 and an explicit ladder |
| Demand factors x0.5 ... x1.5 | grid | none | **replaced** by the declared family ranges |
| Confidence level 95% | 0.95 | convention | kept (statistical convention) |
| 30 replications | 30 | project blueprint protocol | kept; achieved precision is reported per metric |
| Solver time limit, integer scale of CP-SAT | 60 s, 1e6 | technical | kept; status and rounding bound are reported |
| Random seeds | 20261122 | provenance | kept (reproducibility) |

## Distributional families
The data gives only means for demand, up time and repair time. Poisson arrivals and exponential
up/down times are the minimal-information choice for a given mean rate; they are a modelling
convention, stated in `docs/simulation-model.md`, not a measured distribution.

## Consequence of removing what the data does not support
- The layout reaches the simulation through distance (handling cost) and, since schema 1.1.0, through
  the transporter speed, load/unload time and per-vehicle failures stored in the dataset: moves
  take `empty leg + load/unload + loaded distance / speed`, so layouts can change lead time, WIP and
  transporter load. The effect found is small and mostly not significant (S2: -0.008 h of 27 h)
  because loaded savings are offset by longer empty repositioning and queueing at D05/D06 dominates. Speed and load/unload are fictitious dataset values,
  not measurements.
- The optimum moves from "relocate 3 departments" (old weighted objective) to "relocate 7"
  (cheapest handling cost without any price on moving); the frontier shows the cheaper-to-implement
  alternatives.

## Phase 2 thresholds
The flow-ratio thresholds (0.60/0.30/0.10), proximity gaps and numeric REL weights in `configs/slp.yaml`
classify and draw the Phase 2 diagnostics (relationship diagram, judgment-vs-flow discrepancy). They
are conventions for presentation and feed no layout, optimization or simulation result.
