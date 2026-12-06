# Bottleneck and S4 (demand sensitivity) report: FF-SLP-002

> **SYNTHETIC (fictitious) data**, dataset information only (`docs/parameter-audit.md`). Added machines are HYPOTHETICAL copies of existing ones (ids `WHATIF-*`). 30 replications, common random numbers, 95% t-intervals, `scripts/run_bottleneck_s4.py`.

## A. Where is the bottleneck?
As-is data (16 working h/day, 320 h):

| Dept | Offered load | Simulated utilization | Mean queue wait per step |
|---|---:|---:|---:|
| D05 | 1.28 | 0.953 | **34.2 h** |
| D06 | 1.11 | 0.938 | **5.9 h** |
| D04 | 0.65 | 0.634 | 0.46 h |
| all others | 0.24 to 0.52 | 0.19 to 0.51 | <= 0.22 h |

**D05 is the bottleneck, D06 the second.** Nearly all waiting happens in front of them.

### Capacity ladder (no utilization target; stability condition only)
One machine is added at a time to the most loaded department until every offered load is below 1 (the condition for a queue not to grow without bound):

| Step | Added | Max offered load | Throughput un/day | Lead time h | Queue time h | Batches left |
|---:|---|---:|---|---|---|---|
| 0 | none | 1.28 | 842.7 [835.7, 849.6] | 26.9 | 21.0 | 89 |
| 1 | D05 | 1.11 | 874.1 [869.8, 878.3] | 23.2 | 17.3 | 72 |
| 2 | D06 | 0.88 | 968.0 [951.9, 983.8] | 8.5 [8.1, 8.8] | 2.5 | 16 |

Two hypothetical machines (one at D05, one at D06) are the minimum that makes the plant stable. Throughput then reaches 97% of demand and lead time falls from 26.9 h to 8.5 h. Layout S2 vs S0 at step 2: throughput, lead time and queue time identical (0 difference); handling cost per day lower by 331.8 [326.1, 337.4] (S0 694.1, S2 362.3). Handling cost rises with capacity because more batches reach the later departments.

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
| ALL_LOW | 0.995 | 754.7 [743.8, 765.6] | 13.4 | 23 |
| ALL_HIGH | 1.55 | 862.2 [858.2, 866.2] | 46.2 | 210 |
| FAM-CONTROL_HIGH | 1.30 | 845.6 [839.4, 851.8] | 27.8 | 95 |
| FAM-HOUSING_HIGH | 1.34 | 861.6 [857.1, 866.2] | 32.3 | 119 |
| FAM-SENSOR_HIGH | 1.47 | 856.7 [852.3, 861.1] | 40.1 | 167 |

Even the lowest declared demand leaves D05 at 0.995, the edge of stability, and every other scenario is above 1, so the current capacity is at or beyond its limit across the whole declared demand range. Throughput saturates at roughly 860 units/day, which is the D05 capacity.

## Not covered
Cost variation (`handling_cost_per_unit_m_range` is also declared in the data and could be a further scenario set), time effects of layout (no transport speed in the data), validation against real data.
