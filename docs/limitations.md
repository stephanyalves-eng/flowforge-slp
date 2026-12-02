# Limitations

1. **All data is synthetic.** No value is a measurement of a real plant.
2. **No engines yet.** SLP analysis, CRAFT, CP-SAT and SimPy are not implemented; no cost, distance, throughput or lead-time result exists.
3. **Slot-based placement.** Departments cannot be rotated or placed freely; compatibility is dimensional fit only.
4. **Restrictive slot geometry.** With 2240 m² of departments in a 2400 m² plant and a corridor, slots are tight (widths 8.5–16.75 m, depth 19 m), so few alternative assignments are feasible. This limits later optimization freedom and may motivate a different slot set (recorded in `docs/decisions.md` if changed).
5. **Circulation not validated.** A single 2 m corridor is a placeholder; aisle widths, fire egress and safety clearances are not checked.
6. **Hard separation is slot-based** and therefore conservative; it is not a validated safety distance.
7. **Rework and scrap.** `rework_rate` is stored but produces no extra material flow; scrap is zero.
8. **REL chart is unreviewed.** Qualitative relationships await human review.
9. **Flows are per-product averages** (fractional `trips_per_day` allowed); no scheduling or batching dynamics.
10. **Experiments/results schemas are untested against real runs** because no engine produces them.
11. **Coverage** is measured on implemented code only; the 85% target applies to domain code once engines exist.
