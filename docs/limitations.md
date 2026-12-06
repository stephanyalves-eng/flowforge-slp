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
- All weights (alpha, beta, gamma), the horizon (240 days) and the relocation cost (150 per m2) are
  **unvalidated placeholders**. Results change with them (see the sensitivity table in `docs/validation-report.md`).
- Routed distance is a corridor-rectangle Manhattan model, not a measured travel path; multi-corridor
  routes are an upper bound. No congestion, no vehicle kinematics, no aisle width effects.
- CRAFT finds a local optimum of a swap/relocate neighbourhood only. On FF-SLP-002 it stays at the
  baseline under alpha=beta=gamma=1 although a better layout exists.
- CP-SAT optimality is proven for the integer-scaled model (bounded rounding error), within the slot
  discretization; it is not optimality for the real plant.
- Layouts are restricted to the predefined slots; continuous placement is not modelled.
- S4 scales all products' demand together; non-uniform demand shifts are not covered (see `docs/bottleneck-and-s4-report.md`).
- Solver runtime is machine dependent; reported runtimes are observations, not guarantees.

## Simulation (Phase 4)
See `docs/simulation-model.md`. In short: process variability, transport speed, load/unload time, rework and failure distributions are unvalidated placeholders; the model has no warm-up justified by data, no transporter congestion, no buffer limits and no dispatching rules; the base calendar overloads D05 and D06 (offered load 1.28 and 1.11), so lead time, queue time and WIP in that calendar depend on the 320 h horizon. Confidence intervals come from 30 replications of a synthetic model and say nothing about a real plant.
