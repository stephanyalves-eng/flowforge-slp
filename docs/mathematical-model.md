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

# Optimization model (Phase 3, data-only)

## Routed distance
`D(k, l)` between slot access points is the shortest path over the corridor rectangles: Manhattan
within a convex corridor rectangle, with portal nodes where corridors intersect. L-shaped legs
crossing an obstacle are dropped. A slot without a route has `D = inf` (never 0). Distances between
slots in different corridors use the shortest portal path (an upper bound on a true walkable route).

## Objective (uses only dataset information)
With `s(i)` the slot of department `i` and `K_ij` the directed handling cost rate from the From-To
matrix (flows x `handling_cost_per_unit_m`, currency per metre per day):

- `C(s) = sum_{i<j} (K_ij + K_ji) * D(s(i), s(j))`: handling cost per day (currency/day).
- `Z(s) = C(s) / C(baseline)`: relative handling cost (baseline = 1). This is the minimized quantity.

Hard constraints from the data (never traded against cost): slot fit, fixed departments keep their
slot, one department per slot, hard separations (`min_separation_m` of the REL records), and finite
routed distance for every pair that carries flow.

No weights, relocation prices or time horizons are used, because the data contains none.
Disruption is measured with data only: number of relocated departments and their floor area.

## Optional extensions (disabled in the pipeline)
`CostModel` can add a REL term `beta * P / Pn` (needs numeric REL weights) and a relocation term
`gamma * R / C0` (needs a price per m2 and a horizon). They exist for users who supply those
values; the dataset provides none, so `build_cost_model` sets `beta = gamma = 0` by default and the
scenarios never enable them. The numeric REL weights in `configs/slp.yaml` feed only the Phase 2
relationship diagram.

## Relocation/cost frontier (S3)
Instead of choosing a relocation budget, `solve_cpsat(max_relocations=k)` is solved for every
`k` below the number of moves the global optimum needs. Each distinct layout is a frontier point:
the cheapest layout using at most `k` moves. The reader sees the whole trade-off.

## CP-SAT linearization
`x[i,k]` binary assignment; `y[i,j,k,l]` (i<j) equals `x[i,k]*x[j,l]` enforced by the marginals
`sum_l y = x[i,k]` and `sum_k y = x[j,l]`. Coefficients are rounded to integers after multiplying by
`cost_scale`; CP-SAT proves optimality of that integer model, and the exact float objective of the
returned layout is recomputed. The difference is bounded by `0.5 * (number of cost terms) / cost_scale`
(6.5e-6 on FF-SLP-002). Single worker, fixed seed; a second solve fixes the objective and minimizes
(fewer moves, lexicographic slot tuple) so ties resolve deterministically.

## Complexity
- Assignment with pair costs is a quadratic assignment problem: NP-hard. The CP-SAT model has
  O(n*m) assignment variables and O(n^2*m^2) pair variables (59 and 425 on FF-SLP-002 after pruning).
- Exhaustive enumeration: O(m!/(m-n)!) worst case. Verifier only; used when at most 50,000 feasible assignments exist.
- CRAFT: each iteration evaluates O(n^2 + n*m) neighbours at O(n^2) cost each. Local optimum only; it
  terminates because each accepted move strictly lowers the objective over a finite set.
