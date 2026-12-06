# Dispatch and waiting-point policies (FF-SLP-002)

> **SYNTHETIC (fictitious) data.** Script: `scripts/run_dispatch_study.py`; policies in `SimOptions(dispatch=..., parking=...)` (`src/flowforge/simulation/model.py`). 30 replications, common random numbers, 95% intervals; differences are paired against `first_idle/stay` (the default); * = interval excludes 0.

## Policies
- **Dispatch** `first_idle` (default: the vehicle idle for the longest time) or `nearest` (the idle vehicle with the shortest routed empty leg to the pickup; ties by fleet order). Waiting trips are served first-come-first-served by the first vehicle that frees up.
- **Parking** `stay` (default: a vehicle waits where its last drop-off was) or `home`: when no trip is waiting, the vehicle drives empty to its waiting point. The waiting points are not chosen by hand: they are the k departments (k = number of vehicles) minimizing the expected empty distance to the next pickup, `sum_a out_a * min_h D(h, a)` (p-median), with `out_a` the trips per day leaving department a in the flow data and D the routed distance of the layout. The return trip is not interrupted by new requests (a documented simplification).

Dispatch and parking rules are structural choices, not data values; none is assumed best.

## Results
## S0

| Policy | empty_distance_m_per_day | lead_time_h_mean | transporter_utilization | transport_wait_h_mean | throughput_units_per_day |
|---|---:|---:|---:|---:|---:|
| first_idle/stay | 7,084.23 | 27.119 | 0.189 | 0.001 | 842.150 |
| nearest/stay | 6,355.52 (-728.715*) | 27.108 (-0.010) | 0.186 (-0.003*) | 0.001 (0.000) | 842.317 (0.167) |
| first_idle/home | 12,962.22 (5,877.990*) | 27.145 (0.026*) | 0.211 (0.023*) | 0.001 (0.000) | 842.117 (-0.033) |
| nearest/home | 11,619.41 (4,535.175*) | 27.136 (0.018*) | 0.206 (0.017*) | 0.001 (-0.000*) | 842.250 (0.100) |

## S2

| Policy | empty_distance_m_per_day | lead_time_h_mean | transporter_utilization | transport_wait_h_mean | throughput_units_per_day |
|---|---:|---:|---:|---:|---:|
| first_idle/stay | 8,797.31 | 27.112 | 0.177 | 0.001 | 842.383 |
| nearest/stay | 7,115.73 (-1,681.586*) | 27.098 (-0.014*) | 0.171 (-0.006*) | 0.001 (-0.000*) | 842.317 (-0.067) |
| first_idle/home | 17,353.63 (8,556.314*) | 27.146 (0.034*) | 0.210 (0.033*) | 0.001 (0.000*) | 842.050 (-0.333*) |
| nearest/home | 12,501.28 (3,703.971*) | 27.119 (0.007) | 0.192 (0.014*) | 0.001 (-0.000*) | 842.367 (-0.017) |

## S3-K3

| Policy | empty_distance_m_per_day | lead_time_h_mean | transporter_utilization | transport_wait_h_mean | throughput_units_per_day |
|---|---:|---:|---:|---:|---:|
| first_idle/stay | 7,783.82 | 27.106 | 0.179 | 0.001 | 842.350 |
| nearest/stay | 6,651.33 (-1,132.487*) | 27.098 (-0.008*) | 0.175 (-0.004*) | 0.001 (-0.000*) | 842.433 (0.083) |
| first_idle/home | 14,254.60 (6,470.776*) | 27.140 (0.034*) | 0.204 (0.025*) | 0.001 (-0.000) | 842.217 (-0.133) |
| nearest/home | 11,002.58 (3,218.757*) | 27.126 (0.020*) | 0.191 (0.012*) | 0.001 (-0.000*) | 842.333 (-0.017) |


## Findings
- **`nearest/stay` is the best policy in all three layouts**: it cuts empty distance by 10% (S0), 19% (S2) and 15% (K3), with a small but mostly significant reduction in lead time (at most 0.014 h) and transporter utilization (0.3 to 0.6 points).
- **Waiting points hurt**: `home` roughly doubles empty distance. In this plant a batch's next pickup tends to be near the department where the previous trip ended (routings are chains), so a vehicle that stays is already well placed, while returning to a fixed point is extra empty travel. Even the p-median points, which are optimal for a vehicle that is idle at a random time, cannot beat staying put.
- Throughput does not change (the fleet is never the bottleneck); transport wait stays near 0.001 h under every policy.
- The empty-leg estimate in `docs/transport-study.md` assumes first-idle/stay dispatch; with `nearest` the real empty distance is lower than estimated.
- Layout ranking is unchanged under every policy (S2 saves the most loaded distance, K3 stays the selected S3 point). The default stays `first_idle/stay` so earlier results remain reproducible; switching the default to `nearest/stay` is a one-line decision.
