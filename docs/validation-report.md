# Validation report: Phase 3 optimization (FF-SLP-002)

> **SYNTHETIC data** (seed 20261122). Weights, horizon and relocation cost are unvalidated placeholders.
> Nothing here measures a real plant. Numbers come from `scripts/run_optimization.py` as run on 2026-12-06.

## Scenarios (alpha = beta = gamma = 1, horizon 240 days)

| Scenario | Method | Status | Claim | Z | Handling/day | Relocated | Verified by enumeration |
|---|---|---|---|---:|---:|---|---|
| S0 | baseline | BASELINE | not_applicable | 1.4560 | 707.8 | - | n/a |
| S1 | CRAFT | LOCAL_OPTIMUM | local_optimum_only | 1.4560 | 707.8 | - | n/a |
| S2 | CP-SAT | OPTIMAL | proven_optimal_scaled_model | 1.2288 | 476.1 | D05, D08, D09 | yes |
| S3 | CP-SAT (1-2 moves) | OPTIMAL | proven_optimal_scaled_model | 1.5195 | 592.0 | D05, D09 | yes |

CP-SAT: 59 assignment variables, 700 pair variables; S2 bound 1.228823, gap 0, runtime 0.37 s;
S3 bound 1.519524, gap 0, runtime 0.08 s; rounding bound 1.25e-5. All four layouts pass the geometry checks (0 issues).
Feasible assignments: 1992, so exhaustive enumeration was possible and agreed with CP-SAT for S2 and S3.

## Findings, stated plainly
1. **S2 beats the baseline** by 0.227 in Z (about 33% lower handling cost per day, 707.8 to 476.1), but only because it relocates three departments; relocation cost is included in Z at the placeholder rate.
2. **CRAFT did not improve S0.** Under these weights no single swap/relocate improves Z. This is a limit of the heuristic, not a statement that the baseline is good.
3. **S3 is worse than S0 in Z** (1.5195 vs 1.4560): with at most two moves, the relocation cost outweighs the handling gain. It is reported, not tuned.
4. Results depend strongly on the placeholder weights (sensitivity below). Do not use these numbers for decisions.

## Weight sensitivity (alpha = 1; exhaustive optimum vs CRAFT from baseline)
See the full 20-row table in `data/processed/optimization/report.md` (regenerate with the script). Highlights:
- gamma >= 1 with beta = 0: optimum equals the baseline (relocation never pays).
- gamma = 0.25, beta = 0.5: CRAFT is 0.4053 above the optimum (worst case in the grid).
- beta = 2, gamma between 0.25 and 1: CRAFT reaches the optimum (D05, D08, D09); at gamma = 0 or 2 it does not (gaps 0.0893 and 0.1270).

## Verification
- Hand-calculated objective on a 3-department fixture; hand-calculated routed distances.
- CP-SAT equals exhaustive enumeration on 60 random small instances (Hypothesis) and the dataset scenarios.
- CRAFT never worse than baseline, never better than the optimum, strictly improving history.
- Determinism: identical results across repeated runs.
- Test suite: 130 passed, coverage 98% (see CI).

## Not covered
S4 demand sensitivity; weight validation; routing validation against measured paths; simulation (Phase 4).
