# Limitations

1. **All data is synthetic.** No value is a measurement of a real plant.
2. **No optimization or simulation engines yet.** CRAFT, CP-SAT and SimPy are not implemented; the only cost figures are SLP diagnostics under an approximate distance, and no throughput or lead-time result exists.
3. **Slot-based placement.** Departments cannot be rotated or placed freely; compatibility is dimensional fit only.
4. **Restrictive slot geometry (measured).** With 2240 m² of departments in 2280 m² of usable area (98.2% utilization) and slots equal to the baseline footprints, `analyze_space` counts exactly **4 feasible complete assignments** (fit + fixed D01/D10 + the 15 m D05/D09 separation). Four candidates give CRAFT/CP-SAT almost nothing to optimize; extra slots cannot fit inside 2400 m². Mitigation: the FF-SLP-002 case (80 × 40 m = 3200 m², two spare slots) admits 1992 feasible assignments (exact). It is no longer 2400 m², so results on it must not be described as the compact 2400 m² plant (decisions #12).
5. **Circulation not validated.** A single 2 m corridor is a placeholder; aisle widths, fire egress and safety clearances are not checked.
6. **Hard separation is slot-based** and therefore conservative; it is not a validated safety distance.
7. **Rework and scrap.** `rework_rate` is stored but produces no extra material flow; scrap is zero.
8. **REL chart is unreviewed.** Qualitative relationships await human review.
9. **Flows are per-product averages** (fractional `trips_per_day` allowed); no scheduling or batching dynamics.
10. **Experiments/results schemas are untested against real runs** because no engine produces them.
11. **SLP thresholds are assumptions.** Flow ratios (0.60/0.30/0.10), proximity gaps (5/15/30 m, X >= 10 m) and REL weights are configurable placeholders in `configs/slp.yaml`, not standards.
12. **Approximate distances.** SLP diagnostics use Manhattan distance between slot centroids (labelled `APPROXIMATE_MANHATTAN_CENTROID`); the corridor network, blocked routes and slot access points are not used yet.
13. **Flow-derived closeness depends on one number**: the maximum pair flow, so a single dominant pair compresses every other ratio.
14. **Coverage** is measured on implemented code only; the 85% target applies to domain code once engines exist.

## Optimization (Phase 3)
- The objective is the handling cost per day from the dataset. There is no price for relocating a department, so the global optimum moves 7 of 10 departments; the relocation/cost frontier (S3) shows cheaper-to-implement alternatives, and the owner selected K3 (3 departments, 580 m2); that choice is a preference, not derived from the data.
- REL ratings are qualitative in the data; they constrain only through the hard separations and are reported as a diagnostic. The numeric REL weights of `slp.yaml` are not used for any layout.
- Routed distance is a corridor-rectangle Manhattan model, not a measured travel path; multi-corridor routes are an upper bound. No congestion, no aisle width effects.
- CRAFT finds a local optimum of a swap/relocate neighbourhood only (566.76 vs the proven 368.09 per day on FF-SLP-002).
- CP-SAT optimality is proven for the integer-scaled model (bounded rounding error) within the slot discretization; layouts are restricted to the predefined slots.
- S4 uses the declared family demand ranges; the declared cost-per-unit-metre ranges are not yet used as scenarios.

## Simulation (Phase 4)
See `docs/simulation-model.md` and `docs/parameter-audit.md`.
- **Small, assumption-driven time effect of layout.** Speed (1.5 m/s) and load/unload (1 min) are fictitious dataset values (schema 1.1.0); vehicles are individual (own position and failures); the default dispatch is the nearest idle vehicle with vehicles staying at their last drop-off; first-idle dispatch and waiting points are options (`docs/dispatch-study.md`: nearest/stay is best, waiting points hurt; a nearest-pickup queue rule changes empty distance by under 0.5% and is not enabled, because only about 10% of trips wait); the handling-cost objective ignores empty legs (their expected length is estimated and optimized separately in `docs/transport-study.md`, which overestimates by about 28% against the simulation under nearest dispatch but ranks layouts correctly). Layout effects on time are therefore only as credible as those values.
- Process times are deterministic (the data has point values); randomness comes from Poisson demand, exponential failures and geometric rework, whose families are conventions for a given mean.
- The plant is overloaded at D05 (1.28) and D06 (1.11), so lead time, queue time and WIP depend on the 320 h horizon; there is no steady state. No warm-up is used.
- Machine pools are shared per department; no buffer limits, dispatching rules or transporter congestion; time counts working hours only.
- Confidence intervals come from 30 replications of a model of fictitious data.

## App and BI (Phase 5)
- The Data Manager can optimize and simulate any valid dataset, but a run takes tens of seconds to minutes depending on replications.
- Investment and relocation prices are fictitious dataset values (area x rate); payback is simple and undiscounted. All values are synthetic.
- The Power BI project under `dashboards/powerbi` is generated from specifications and statically checked; its DAX was not executed in Power BI Desktop in this repository (expected values: `dashboards/powerbi/VALIDATION.md`).
- Visual checks were done in a desktop viewport; screen-reader behaviour of Plotly is limited to the text alternative and data tables provided.

## Lead time versus transit time (finding F7)
- Simulated lead time is about 27.1 h for every layout and the paired intervals include 0: the plant
  is overloaded at assembly and surface treatment, so queueing dominates.
- The part of lead time that a layout controls is the transit time of a batch (vehicle wait plus
  travel), metric `transit_time_h_mean`. It is 0.7 to 0.8% of lead time, and it does differ: the
  global optimum (S2) cuts it by about 1.0 minute per batch (8%) and S3-K3 by about 0.8 minute
  (6.5%), with paired intervals that exclude 0. Transit time is a minor result; handling cost and
  vehicle distance remain the main reasons to relocate.
