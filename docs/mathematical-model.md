# Mathematical model: SLP (Phase 2)

Implemented in `flowforge.slp`. Optimization models (CRAFT, CP-SAT) are not implemented yet.

## Sets and data
Departments *i, j* in *D* (sorted by id). Products *p*, each with demand *q_p* (units/day) and an
ordered route *r_p = (d_1, ..., d_k)*. Each consecutive pair becomes a flow record with
*trips_p,e* (trips/day), *u_p,e* (units/trip) and a unit cost *c_p* (currency per unit·m).

## From-To matrices (directed)
For an edge *e = (i -> j)*:

- Flow in units: `F_ij = Σ_p Σ_{e=(i,j) in r_p} trips_p,e · u_p,e`  (units/day)
- Trips: `T_ij = Σ_p Σ_e trips_p,e`  (trips/day)
- Cost rate: `K_ij = Σ_p Σ_e trips_p,e · u_p,e · c_p`  (currency/(m·day))

The three are never mixed. A daily cost needs a distance: `cost_ij = K_ij · D_ij` (currency/day).
The undirected flow is `S_ij = F_ij + F_ji`.

**Conservation (tested):** `Σ_ij F_ij = Σ_p q_p · (k_p - 1)`; `F_ii = 0`; `F >= 0`; the matrices
of single products add up to the total.

## Dominant flows
Directed flows sorted by `F_ij` (ties by ids) until their cumulative share of `Σ F` reaches the
configured level (default 80%).

## Product-quantity (P-Q) analysis
Products sorted by demand; share and cumulative share reported. ABC class uses the cumulative share
*before* adding the product, so the product that crosses a boundary stays in the higher class
(defaults: A below 80%, B below 95%, C otherwise).

## Flow-derived closeness
`ratio_ij = S_ij / max_kl S_kl`, then A if ratio >= a_ratio, E if >= e_ratio, I if >= i_ratio,
O if ratio > 0, U if 0 (defaults 0.60 / 0.30 / 0.10, in `configs/slp.yaml`). These cut-offs are
configurable assumptions. X is never derived from flows.

## Comparison with qualitative judgments
Ordinal levels A=4, E=3, I=2, O=1, U=0. A pair is listed for human review when
`|level_flow - level_judgment| >= discrepancy_min_level_gap` (default 2). Qualitative X with
positive flow is always listed. Nothing is overwritten.

## REL weights
`W_ij` numeric weight of the qualitative closeness (default A 16, E 8, I 4, O 2, U 0, X -16) used
only for the relationship diagram and later objective terms. They are placeholders pending the
sensitivity analysis planned for the optimization phase.

## Space and assignment feasibility
- Usable area = plant area − corridors − obstacles. Feasible only if Σ nominal department areas <= usable.
- Department *d* may use slot *s* iff `w_d <= w_s` and `h_d <= h_s` (no rotation); a fixed department
  may only use its baseline slot.
- A complete assignment is a bijection of departments onto distinct compatible slots such that every
  hard separation pair has slot-to-slot gap >= `min_separation_m`. The number of such assignments
  is counted exactly by backtracking (cap configurable; `count_truncated` flags a lower bound).
  Worst-case complexity is O(n!) but the compatibility lists prune it heavily.

## Distance approximation used in diagnostics
`D_ij ≈ |x_i - x_j| + |y_i - y_j|` between slot centroids (label
`APPROXIMATE_MANHATTAN_CENTROID`). It ignores the corridor network and cannot represent blocked
routes. Costs computed with it describe the synthetic input only and are not performance results.
Routed distances are planned for Phase 3.

## The relationship diagram is not a layout
`build_relationship_graph` returns a weighted `networkx.Graph` flagged `geometric=False`. Edges carry
closeness, REL weight, hard-constraint data and symmetric flow. Nodes carry no coordinates.
