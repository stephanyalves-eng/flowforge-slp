# Simulation report: layouts on FF-SLP-002

> **SYNTHETIC (fictitious) data.** Only dataset information is used: calendar (2 shifts x 8 h = 16 working h/day) and horizon (20 days = 320 h) from the plant data; deterministic process times; Poisson demand, exponential failures (data MTBF/MTTR) and geometric rework. 30 replications, common random numbers, 95% t-intervals, `scripts/run_simulation.py`.

## The plant is overloaded
Offered load (expected demand over available capacity, including failures and rework): **D05 1.28, D06 1.11**; every other department 0.24 to 0.65. Total demand is 1001 units/day; throughput is 842.3 [835.4, 849.2] units/day (84%), and about 90 batches [80, 99] are still in the system at the end. Queue time (21.0 h), lead time (27.1 h) and WIP are products of the 320 h horizon, not steady-state values. This is a property of the data, not of the layout.

## Transport model (from the dataset, schema 1.2.0)
Three transporter resources, one per vehicle, each with `speed_m_s` 1.5, `load_unload_min` 1.0 and MTBF/MTTR from the declared ranges (fictitious values, same status as every other dataset value; 0.3% of fleet time down). **A batch move needs `ceil(batch size / units_per_trip)` vehicle trips**, where `units_per_trip` is the trip capacity declared on the flow (HOUSING and CONTROL batches need 2 trips, SENSOR 1); trips run in parallel on separate vehicles. Each trip takes the first idle vehicle, which first drives **empty** from its last drop-off department to the pickup department (routed distance of the layout; none before its first move), then loads and drives the loaded leg. The dispatch rule (first idle vehicle) is a structural choice, not a data value.

Correction: an earlier version moved a whole batch as one trip, which undercounted vehicle trips by half for two of the three families (loaded metres and transporter utilization were about half of what the flow data implies). Handling cost was not affected (units x distance x unit cost).

## What a layout changes (paired differences against S0, same seeds; * = 95% CI excludes 0)

| Layout | Loaded m/day | Empty m/day | Handling cost/day | Lead time h | WIP units | Transporter util. |
|---|---:|---:|---:|---:|---:|---:|
| S0 | 9913 | 7084 | 634.6 | 27.119 | 1859.4 | 0.189 |
| S1 (CRAFT) | -2004* | +449* | -127.5* | -0.013 | -0.48* | -0.006* |
| S3-K1 | -291* | +686* | -17.2* | +0.001 | +0.28 | +0.002* |
| S3-K2 | -1819* | +945* | -115.7* | -0.003 | -0.38 | -0.003* |
| S3-K3 (selected) | -3183* | +700* | -203.4* | -0.013* [-0.020, -0.006] | -0.62* | -0.010* |
| S3-K5 | -4005* | +676* | -238.8* | -0.017* | -0.49* | -0.013* |
| S3-K6 | -4191* | +1669* | -271.7* | -0.003 | -0.38 | -0.010* |
| S2 | -4640* | +1713* | -300.5* | -0.007 [-0.021, 0.007] | -0.45 | -0.011* |

- **Layouts shorten loaded travel but lengthen empty travel.** S2 saves 4640 loaded m/day but adds 1713 empty m/day (+24% of S0's empty distance). Lead time differences are at most 0.017 h (about 1 minute of 27 h); only S3-K3 and S3-K5 are significant. Transport is 19% utilized with a 1 min load/unload per trip regardless of layout, while lead time is dominated by waiting at D05/D06.
- Transport wait is about 0.001 h in every layout: three vehicles never form a queue, so the fleet is not a bottleneck with the dataset values.
- Realized handling cost of S0 is 634.6 per day, below the planned 707.8, because batches queued at D05/D06 do not travel on. S2 realizes 334.1 vs 368.1 planned. Relative savings agree (planned -48%, simulated -47%).
- Throughput differences are within +-0.5 units/day of 842 (only S1 is marginally significant, +0.45).

See `docs/transport-study.md` for the empty-leg estimate used by the optimizer study.

## Precision (S0, relative CI half-width)
Throughput 0.8%, loaded distance 0.9%, handling cost 1.0%, transporter utilization 1.0%; lead time 7.8%, queue time 10.0%, WIP 9.0%, backlog 10.5% (the latter four depend on the horizon because of the overload).

## Not covered
Smarter dispatch (nearest idle vehicle, parking points), steady-state analysis, validation against real data. The transporter speed and load/unload time are fictitious dataset values, not measurements.
