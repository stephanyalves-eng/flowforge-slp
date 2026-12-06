# Dispatch and waiting-point policies (FF-SLP-002)

> **SYNTHETIC (fictitious) data.** Script: `scripts/run_dispatch_study.py`; policies in `SimOptions(dispatch=..., parking=...)` (`src/flowforge/simulation/model.py`). 30 replications, common random numbers, 95% intervals; differences are paired against `nearest/stay` (the default since this study); * = interval excludes 0.

## Policies
- **Dispatch** `nearest` (default: the idle vehicle with the shortest routed empty leg to the pickup; ties by fleet order) or `first_idle` (the vehicle idle for the longest time). Waiting trips are served first-come-first-served by the first vehicle that frees up.
- **Parking** `stay` (default: a vehicle waits where its last drop-off was) or `home`: when no trip is waiting, the vehicle drives empty to its waiting point. The waiting points are not chosen by hand: they are the k departments (k = number of vehicles) minimizing the expected empty distance to the next pickup, `sum_a out_a * min_h D(h, a)` (p-median), with `out_a` the trips per day leaving department a in the flow data and D the routed distance of the layout. The return trip is not interrupted by new requests (a documented simplification).

Dispatch and parking rules are structural choices, not data values; none is assumed best.

## Results
## S0

| Policy | empty_distance_m_per_day | lead_time_h_mean | transporter_utilization | transport_wait_h_mean | throughput_units_per_day |
|---|---:|---:|---:|---:|---:|
| first_idle/stay | 7,084.23 (728.715*) | 27.119 (0.010) | 0.189 (0.003*) | 0.001 (-0.000) | 842.150 (-0.167) |
| nearest/stay | 6,355.52 | 27.108 | 0.186 | 0.001 | 842.317 |
| first_idle/home | 12,962.22 (6,606.704*) | 27.145 (0.037*) | 0.211 (0.025*) | 0.001 (0.000) | 842.117 (-0.200) |
| nearest/home | 11,619.41 (5,263.890*) | 27.136 (0.028*) | 0.206 (0.020*) | 0.001 (-0.000*) | 842.250 (-0.067) |

## S2

| Policy | empty_distance_m_per_day | lead_time_h_mean | transporter_utilization | transport_wait_h_mean | throughput_units_per_day |
|---|---:|---:|---:|---:|---:|
| first_idle/stay | 8,797.31 (1,681.586*) | 27.112 (0.014*) | 0.177 (0.006*) | 0.001 (0.000*) | 842.383 (0.067) |
| nearest/stay | 7,115.73 | 27.098 | 0.171 | 0.001 | 842.317 |
| first_idle/home | 17,353.63 (10,237.899*) | 27.146 (0.047*) | 0.210 (0.039*) | 0.001 (0.000*) | 842.050 (-0.267) |
| nearest/home | 12,501.28 (5,385.557*) | 27.119 (0.020*) | 0.192 (0.021*) | 0.001 (-0.000*) | 842.367 (0.050) |

## S3-K3

| Policy | empty_distance_m_per_day | lead_time_h_mean | transporter_utilization | transport_wait_h_mean | throughput_units_per_day |
|---|---:|---:|---:|---:|---:|
| first_idle/stay | 7,783.82 (1,132.487*) | 27.106 (0.008*) | 0.179 (0.004*) | 0.001 (0.000*) | 842.350 (-0.083) |
| nearest/stay | 6,651.33 | 27.098 | 0.175 | 0.001 | 842.433 |
| first_idle/home | 14,254.60 (7,603.263*) | 27.140 (0.042*) | 0.204 (0.029*) | 0.001 (0.000) | 842.217 (-0.217) |
| nearest/home | 11,002.58 (4,351.244*) | 27.126 (0.028*) | 0.191 (0.017*) | 0.001 (-0.000*) | 842.333 (-0.100) |


## Findings
- **`nearest/stay` is the best policy in all three layouts and is now the default.** Compared with `first_idle/stay` it cuts empty distance by 10% (S0), 19% (S2) and 15% (K3), with a small reduction in lead time (at most 0.014 h) and transporter utilization (0.3 to 0.6 points); the table shows the opposite sign because the reference is now `nearest/stay`.
- **Waiting points hurt**: `home` roughly doubles empty distance. In this plant a batch's next pickup tends to be near the department where the previous trip ended (routings are chains), so a vehicle that stays is already well placed, while returning to a fixed point is extra empty travel. Even the p-median points, which are optimal for a vehicle that is idle at a random time, cannot beat staying put.
- Throughput does not change (the fleet is never the bottleneck); transport wait stays near 0.001 h under every policy.
- The empty-leg estimate in `docs/transport-study.md` assumes first-idle dispatch, so it overestimates under `nearest` (see that document); its ranking of layouts still agrees with the simulation.
- Layout ranking is unchanged under every policy (S2 saves the most loaded distance, K3 stays the selected S3 point).

## Beyond nearest vehicle: queue discipline (checked 2026-12-06)

`SimOptions(queue="nearest")` serves, when a vehicle frees up, the waiting trip whose pickup is closest to it instead of the oldest one (repairs keep priority). Same layouts, 30 replications, CRN; `transport_wait_share` (share of trips that had to wait) was added to the metrics.

- **Transport is not a bottleneck here:** fleet utilization is 17 to 19% and only about 9 to 10% of trips wait at all, for 0.001 h on average. There is almost nothing for a smarter queue rule to reorder.
- `nearest/stay` + `queue-nearest` versus `nearest/stay`: empty distance -0.3% (S0, -20 m/day), -0.5% (S2, -35 m/day), -0.3% (K3, -23 m/day); the intervals exclude 0 but lead time, throughput and waits do not change.
- **Decision:** keep `nearest/stay` with first-come-first-served queue as the default; the queue rule stays as an option (`queue="nearest"`), not enabled. Further dispatch ideas (batching trips, look-ahead, assignment by solver) cannot pay off while 90% of trips find an idle vehicle; they would only matter if demand or fleet size changed (use the what-if tools in `docs/bottleneck-and-s4-report.md`).
