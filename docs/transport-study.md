# Vehicle travel study: empty legs in the optimization (FF-SLP-002)

> **SYNTHETIC (fictitious) data**, dataset information only. Script: `scripts/run_transport_study.py`; code: `src/flowforge/optimization/transport.py`.

## Problem
The handling-cost objective sees only loaded movement. Vehicles also drive empty from the department of their last drop-off to the next pickup, and the simulation showed that layouts optimized for loaded cost lengthen those empty legs (S2: +1713 m/day under first-idle dispatch).

## Estimate (no new parameter)
With first-idle dispatch and a lightly loaded fleet (19% utilization), the vehicle assigned to a move stands where an earlier, unrelated move ended. The drop-off department j of that move and the pickup department a of the new move are then independent draws from the flow data:

`expected empty m/day = sum_{j,a} (in_j * out_a / T) * D(s(j), s(a))`

where `in_j` / `out_a` are trips per day arriving at / leaving a department and `T` the total trips per day (390.7), all from the flows. Both loaded and empty metres are quadratic-assignment terms of the same form as the handling cost, so total vehicle metres per day can be minimized with the same CP-SAT model (S5 = global minimum, S5-K3 = at most 3 relocations).

## Validation against the simulation (30 replications, CRN, default nearest-vehicle dispatch)
| Scenario | Relocated | Handling/day | Loaded m pred | Loaded m sim | Empty m pred | Empty m sim | Total m pred | Lead time h | Diff vs S0 h | Transporter util |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S0 | - | 707.8 | 11,048 | 9,913 | 8,541 | 6,356 | 19,589 | 27.108 | 0.000 | 0.186 |
| S1 | D02 D04 D06 D09 | 566.8 | 8,830 | 7,909 | 9,054 | 6,514 | 17,884 | 27.103 | -0.005 | 0.179 |
| S2 | D02 D03 D05 D06 D07 D08 D09 | 368.1 | 5,801 | 5,273 | 10,302 | 7,116 | 16,103 | 27.098 | -0.010 | 0.171 |
| S3-K1 | D06 | 679.7 | 10,583 | 9,622 | 9,441 | 6,687 | 20,024 | 27.107 | -0.001 | 0.186 |
| S3-K2 | D02 D06 | 581.0 | 9,050 | 8,093 | 9,693 | 6,849 | 18,744 | 27.101 | -0.007 | 0.181 |
| S3-K3 (selected S3) | D05 D08 D09 | 463.2 | 7,225 | 6,730 | 9,251 | 6,651 | 16,476 | 27.098 | -0.010 | 0.175 |
| S3-K5 | D02 D04 D05 D08 D09 | 428.2 | 6,408 | 5,907 | 9,252 | 6,675 | 15,660 | 27.095 | -0.013 | 0.171 |
| S3-K6 | D02 D03 D05 D06 D08 D09 | 401.9 | 6,327 | 5,722 | 10,293 | 7,212 | 16,620 | 27.103 | -0.005 | 0.173 |
| S5 | D02 D04 D05 D07 D08 D09 | 428.2 | 6,408 | 5,906 | 9,115 | 6,494 | 15,523 | 27.093 | -0.015* | 0.171 |
| S5-K3 | D05 D08 D09 | 463.2 | 7,225 | 6,730 | 9,251 | 6,651 | 16,476 | 27.098 | -0.010 | 0.175 |

- The simulation makes 89-93% of the planned trips (batches queued at D05/D06 do not travel on). The estimate assumes **first-idle dispatch**; the simulation now dispatches the nearest idle vehicle, which drives less empty, so the estimate overestimates: 40% as planned and 28% (max 32%) after scaling by the share of trips made. With first-idle dispatch the scaled error was 9% (max 12%). **Its ranking of layouts still agrees with the simulation (rank correlation 0.976 under nearest dispatch, 0.89 under first-idle)**, which is what the optimization needs. It is an estimate, exact only under the independence assumption.

## Findings
- **K3 is also the best 3-move layout for total vehicle distance** (S5-K3 equals S3-K3: D05, D08, D09; 16,476 m/day predicted). The empty-leg effect does not change the S3 choice.
- Unconstrained, minimizing total vehicle metres gives S5 (D02, D04, D05, D07, D08, D09; 15,523 m/day), 5.8% below K3. It has the same handling cost as S3-K5 (428.2/day) and about 0.9% fewer vehicle metres than K5 (15,660).
- S2 (the handling-cost optimum) has 2% fewer vehicle metres than K3 (16,103 vs 16,476) but moves 7 departments.
- Time effects remain small (at most about 1 minute of 27 h lead time, see `docs/simulation-report.md`): the fleet is not a bottleneck.

## Not covered
The estimate of nearest-vehicle dispatch (now the simulation default; `docs/dispatch-study.md`), which breaks the independence assumption; no price per empty metre exists in the data, so empty distance is reported and minimized in metres, not combined with handling cost.
