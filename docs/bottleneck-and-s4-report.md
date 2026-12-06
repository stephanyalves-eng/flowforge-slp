# Bottleneck and S4 (demand and cost sensitivity) report: FF-SLP-002

> **SYNTHETIC (fictitious) data**, dataset information only (`docs/parameter-audit.md`). Added machines are HYPOTHETICAL copies of existing ones (ids `WHATIF-*`). 30 replications, common random numbers, 95% t-intervals, `scripts/run_bottleneck_s4.py`.

## A. Where is the bottleneck?
As-is data (16 working h/day, 320 h):

| Dept | Offered load | Simulated utilization | Mean queue wait per step |
|---|---:|---:|---:|
| D05 | 1.28 | 0.952 | **34.2 h** |
| D06 | 1.11 | 0.937 | **5.9 h** |
| D04 | 0.65 | 0.634 | 0.46 h |
| all others | 0.24 to 0.52 | 0.19 to 0.51 | <= 0.22 h |

**D05 is the bottleneck, D06 the second.** Nearly all waiting happens in front of them.

### Capacity ladder (no utilization target; stability condition only)
One machine is added at a time to the most loaded department until every offered load is below 1 (the condition for a queue not to grow without bound):

| Step | Added | Max offered load | Throughput un/day | Lead time h | Queue time h | Batches left |
|---:|---|---:|---|---|---|---|
| 0 | none | 1.28 | 842.3 [835.3, 849.3] | 27.1 | 21.0 | 90 |
| 1 | D05 | 1.11 | 873.7 [869.5, 877.9] | 23.4 | 17.2 | 72 |
| 2 | D06 | 0.88 | 967.3 [951.4, 983.2] | 8.7 [8.3, 9.0] | 2.5 | 17 |

Two hypothetical machines (one at D05, one at D06) are the minimum that makes the plant stable. Throughput then reaches 97% of demand and lead time falls from 27.1 h to 8.7 h. Layout S2 vs S0 at step 2: throughput and queue time not distinguishable (CI includes 0); lead time shorter by 0.019 h [0.013, 0.024] (about 70 s, 0.2%) and transporter utilization lower by 1.7 points (shorter loaded legs, partly offset by longer empty repositioning); handling cost per day lower by 331.6 [326.0, 337.2] (S0 693.8, S2 362.2). Handling cost rises with capacity because more batches reach the later departments.

## B. S4: demand sensitivity (scenarios declared in the data)
The only demand uncertainty in the data is each family's `demand_per_day_range`. S4 uses exactly those bounds: all products low, all high, and one family at a bound with the rest nominal.

| Scenario | Total demand un/day | Baseline cost/day | Re-optimized cost/day | Regret of nominal S2 | Same layout as S2 |
|---|---:|---:|---:|---:|---|
| ALL_LOW | 800 | 544.3 | 282.4 | 0.00 | yes |
| ALL_HIGH | 1240 | 854.1 | 443.7 | 0.00 | yes |
| FAM-CONTROL low / high | 893 / 1013 | 606.2 / 719.0 | 313.9 / 374.1 | 0.00 | yes |
| FAM-HOUSING low / high | 953 / 1073 | 670.3 / 764.2 | 348.2 / 398.9 | 0.00 | yes |
| FAM-SENSOR low / high | 956 / 1156 | 683.5 / 786.5 | 356.5 / 406.9 | 0.00 | yes |

The S2 layout is the optimum in all eight scenarios, so it is robust across the demand uncertainty the data declares. (Because cost is linear in flow, a uniform demand change never changes the optimum; the per-family scenarios test the non-uniform case and also did not.)

Simulated at as-is capacity (S0, 95% CI):

| Scenario | Max offered load | Throughput un/day | Lead time h | Batches left |
|---|---:|---|---|---|
| ALL_LOW | 1.00 | 754.4 [743.5, 765.3] | 13.6 | 23 |
| ALL_HIGH | 1.55 | 861.5 [857.4, 865.6] | 46.3 | 211 |
| FAM-CONTROL_HIGH | 1.30 | 845.0 [838.9, 851.2] | 28.0 | 96 |
| FAM-HOUSING_HIGH | 1.34 | 861.1 [856.6, 865.6] | 32.5 | 119 |
| FAM-SENSOR_HIGH | 1.47 | 856.1 [851.7, 860.5] | 40.3 | 168 |

Even the lowest declared demand leaves D05 at about 1.00, the edge of stability, and every other scenario is above 1, so the current capacity is at or beyond its limit across the whole declared demand range. Throughput saturates at roughly 860 units/day, which is the D05 capacity.

## C. S4-cost: cost sensitivity (scenarios declared in the data)
`handling_cost_per_unit_m_range` is declared per family. The scenarios use its bounds: all low, all high, one family at a bound. Layouts are re-optimized; S2 and the selected S3 point (K3) are cross-evaluated.

| Scenario | Baseline cost/day | Re-optimized cost/day | S2 regret | K3 regret vs best layout with <= 3 moves | Same K3 layout |
|---|---:|---:|---:|---:|---|
| ALL_LOW | 593.4 | 307.7 | 0.00 | 0.00 | yes |
| ALL_HIGH | 813.9 | 420.9 | 0.00 | 0.00 | yes |
| FAM-CONTROL low / high | 662.0 / 720.9 | 343.4 / 374.7 | 0.00 | 0.00 | yes |
| FAM-HOUSING low / high | 675.0 / 739.1 | 349.5 / 383.8 | 0.00 | 0.00 | yes |
| FAM-SENSOR low / high | 672.1 / 769.5 | 351.0 / 398.5 | 0.00 | 0.00 | yes |

S2 is the global optimum and K3 the best 3-move layout in all eight cost scenarios, so neither choice depends on where in the declared cost range the true unit costs lie. (Unlike demand, family-specific cost changes are non-uniform across the flows, so this is a real test.)

## Not covered
Dispatch rules other than first idle vehicle, validation against real data.
