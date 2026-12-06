# Validation report: Phase 3 optimization (FF-SLP-002)

> **SYNTHETIC (fictitious) data**, seed 20261122. The objective is the handling cost per day computed
> from the dataset (flows, cost per unit-metre, routed distances). No weights, prices or horizons
> are used (see `docs/parameter-audit.md`). Numbers come from `scripts/run_optimization.py`.
> Relocation prices (schema 1.3.0) enter only the investment and payback figures of `docs/case-study.md`, never the objective.

## Scenarios and the relocation/cost frontier

| Scenario | Method | Claim | Handling/day | vs S0 | Departments moved | Area moved m2 | Verified by enumeration |
|---|---|---|---:|---:|---:|---:|---|
| S0 | baseline | not_applicable | 707.81 | 1.000 | 0 | 0 | n/a |
| S1 | CRAFT | local_optimum_only | 566.76 | 0.801 | 4 (D02 D04 D06 D09) | 1160 | n/a |
| S3-K1 | CP-SAT, <= 1 move | proven_optimal_scaled_model | 679.71 | 0.960 | 1 (D06) | 320 | yes |
| S3-K2 | CP-SAT, <= 2 moves | proven_optimal_scaled_model | 580.96 | 0.821 | 2 (D02 D06) | 620 | yes |
| S3-K3 | CP-SAT, <= 3 moves | proven_optimal_scaled_model | 463.22 | 0.654 | 3 (D05 D08 D09) | 580 | yes |
| S3-K5 | CP-SAT, <= 5 moves | proven_optimal_scaled_model | 428.16 | 0.605 | 5 | 1180 | yes |
| S3-K6 | CP-SAT, <= 6 moves | proven_optimal_scaled_model | 401.91 | 0.568 | 6 | 1420 | yes |
| S2 | CP-SAT global | proven_optimal_scaled_model | **368.09** | **0.520** | 7 (D02 D03 D05 D06 D07 D08 D09) | 1580 | yes |

K = 4 gives the same layout as K = 3 and K = 7 the same as S2, so they are not repeated. All layouts
pass the geometry checks (0 issues). CP-SAT gaps are 0; the rounding bound of the integer-scaled
model is 6.5e-6 of relative cost. The feasible set has 1992 assignments, so enumeration confirmed
every CP-SAT result.

## Findings
1. **The global optimum cuts handling cost by 48%** (707.81 to 368.09 per day) but moves 7 of 10 departments (1580 m2). Without any price for moving, nothing in the data limits the number of moves, so this is the cost-minimal layout, not a recommendation.
2. **The frontier shows the trade-off.** One move (D06) saves 4%; two moves 18%; three moves (D05, D08, D09) 35% for only 580 m2 moved, less floor area than K=2 (620 m2). Choosing among these needs a cost or disruption criterion that the data does not provide.
3. **CRAFT stops at a local optimum** (566.76, 20% below baseline) and misses the proven optimum by 198.67 per day. It is reported as a heuristic only.
4. **Qualitative REL check** (mean routed distance of A-rated pairs): 32.2 m (S0), 27.3 (S1), 16.6 m (S2). The optimum also brings A-rated pairs closer without using any numeric REL weight. X pairs stay within their hard separation.

## Verification
- Hand-calculated objective and routed distances on a 3-department fixture.
- CP-SAT equals exhaustive enumeration on 60 random small instances (Hypothesis) and on the dataset scenarios.
- CRAFT never worse than the baseline, never better than the optimum, strictly improving history.
- The frontier is monotone: more allowed moves never cost more.
- Determinism: identical results across repeated runs.

## Not covered
Cost of moving a department, REL weights, a price per empty vehicle metre, validation against real data.
