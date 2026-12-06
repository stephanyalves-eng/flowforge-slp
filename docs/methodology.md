# Methodology (Foundation + SLP phases)

The data/validation foundations and the simplified SLP engine exist (formal definitions in
[mathematical-model.md](mathematical-model.md)). Optimization and simulation methods are specified
in the blueprint and will be documented here as they are implemented.

## FF-SLP-001 synthetic case
- Fictitious electromechanical components plant: 60 m × 40 m = **2400 m²**, two shifts of 8 h, 20 days/month.
- 10 departments, nominal area 2240 m² (the 160 m² difference is a preliminary reserve, **not** a validated circulation, infrastructure or safety allowance).
- 3 families (motor housings, sensor modules, control units), 2 products each, routed through 8–10 of the departments.
- A 2 m corridor runs across the plant at y = 19–21 m. Two 19 m-deep bands (south, north) hold the departments.
- Departments are 19 m deep; widths follow area ÷ 19 on a 0.25 m grid, so footprints deviate from nominal area by at most 2% (validated).
- Baseline slots are one per department, taken from an arbitrary "grown organically" arrangement. The baseline is illustrative, not engineered.
- D01 (Receiving) and D10 (Shipping) are fixed (dock doors). D05 (Surface Treatment) and D09 (Finished Goods) carry a hard 15 m separation (chemical risk).
- Random draws (demand, process/setup times, rework rates, handling cost, MTBF/MTTR) use fixed ranges in `configs/plant.yaml` and a recorded seed.

## FF-SLP-002 (expanded plant)
`configs/plant_ff-slp-002.yaml`: the same departments, products, flows and REL on an 80 m × 40 m plant (3200 m²) with a 2 m corridor and two empty spare slots in the baseline (16.75 m in the south band, 12.5 m in the north band). The north band is right-aligned so the shipping dock D10 touches the plant edge. Extra free width (unused floor) is not allocated and not validated as circulation. Slot freedom rises from 4 to 1992 feasible assignments (exact count). Generate it with `uv run python scripts/generate_dataset.py --config configs/plant_ff-slp-002.yaml --out data/synthetic/FF-SLP-002`.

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

## SLP engine (Phase 2)
Pipeline: P-Q and product-process analysis -> directed From-To matrices (units, trips and cost rate
kept separate) -> dominant flows -> flow-derived A/E/I/O/U recommendations -> comparison with the
qualitative REL chart (differences listed for human review, never merged) -> space and
assignment-feasibility checks -> relationship graph -> layout diagnostics. Run it with
`uv run python scripts/run_slp.py` (outputs go to `data/processed/slp/`, git-ignored).

Rules kept: hard safety exclusions stay constraints (counted in feasibility, errors in diagnostics),
flow-derived output is never X, and the relationship graph is explicitly not a geometric layout.
Distances in diagnostics are an approximation (Manhattan between slot centroids, labelled).
Proximity thresholds and flow cut-offs live in `configs/slp.yaml` and are assumptions.

## Verification
Behaviour is verified by unit, property (Hypothesis over random seeds), integration (export/ingest
round trip, DuckDB read, SLP script) and regression tests. SLP formulas are checked against a
hand-calculated 3-department dataset (`tiny_dataset` fixture, expected values derived on paper in
the test comments). Costs shown by diagnostics are approximations on synthetic data, not
performance results; no optimization or simulation result exists.
