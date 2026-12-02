# Methodology (Foundation phase)

Only the data and validation foundations exist. This document records the modelling choices that
later phases inherit; the SLP, optimization and simulation methods are specified in the blueprint
and will be documented here as they are implemented.

## FF-SLP-001 synthetic case
- Fictitious electromechanical components plant: 60 m × 40 m = **2400 m²**, two shifts of 8 h, 20 days/month.
- 10 departments, nominal area 2240 m² (the 160 m² difference is a preliminary reserve, **not** a validated circulation, infrastructure or safety allowance).
- 3 families (motor housings, sensor modules, control units), 2 products each, routed through 8–10 of the departments.
- A 2 m corridor runs across the plant at y = 19–21 m. Two 19 m-deep bands (south, north) hold the departments.
- Departments are 19 m deep; widths follow area ÷ 19 on a 0.25 m grid, so footprints deviate from nominal area by at most 2% (validated).
- Baseline slots are one per department, taken from an arbitrary "grown organically" arrangement. The baseline is illustrative, not engineered.
- D01 (Receiving) and D10 (Shipping) are fixed (dock doors). D05 (Surface Treatment) and D09 (Finished Goods) carry a hard 15 m separation (chemical risk).
- Random draws (demand, process/setup times, rework rates, handling cost, MTBF/MTTR) use fixed ranges in `configs/plant.yaml` and a recorded seed.

## Geometry
Slots are pre-validated rectangles (no continuous placement in the MVP). A department occupies a
rectangle that must fit inside its slot without rotation. Hard separation is checked on slot-to-slot
distance, a lower bound of the real distance, so a pass is conservative. Slot access points sit on a
corridor edge; routed (corridor network) distances arrive in Phase 3 and blocked routes will be
treated as infeasible, never as zero distance.

## Relationships
REL entries from configuration are qualitative placeholders (`source=qualitative`, `reviewed=false`)
and must be reviewed by a person. Flow-derived recommendations will use `source=flow_derived` and
never overwrite qualitative judgments.

## Verification
Behaviour is verified by unit, property (Hypothesis over random seeds), integration (export/ingest
round trip, DuckDB read) and regression tests. No performance, cost or throughput result has been
computed or claimed in this phase.
