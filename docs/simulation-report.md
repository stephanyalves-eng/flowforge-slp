# Simulation report: layouts on FF-SLP-002

> **SYNTHETIC (fictitious) data.** Only dataset information is used: calendar (2 shifts x 8 h = 16 working h/day) and horizon (20 days = 320 h) from the plant data; deterministic process times; Poisson demand, exponential failures (data MTBF/MTTR) and geometric rework. 30 replications, common random numbers, 95% t-intervals, `scripts/run_simulation.py`.

## The plant is overloaded
Offered load (expected demand over available capacity, including failures and rework): **D05 1.28, D06 1.11**; every other department 0.24 to 0.65. Total demand is 1001 units/day; throughput is 842.3 [835.4, 849.2] units/day (84%), and about 90 batches [80, 99] are still in the system at the end. Queue time (21.0 h), lead time (27.1 h) and WIP are products of the 320 h horizon, not steady-state values. This is a property of the data, not of the layout.

## Transport model (from the dataset, schema 1.2.0)
The dataset has three transporter resources, one per vehicle, each with `speed_m_s` 1.5, `load_unload_min` 1.0, MTBF/MTTR drawn from the declared ranges (fictitious values, same status as every other dataset value). Each vehicle has its own position and its own failures (non-preemptive repair, 0.3% of fleet time down). A move takes the first idle vehicle, which first drives **empty** from its last drop-off department to the pickup department (routed distance of the layout; none for a vehicle that has not moved yet), then loads and drives the loaded leg. The dispatch rule (first idle vehicle) is a structural choice, not a data value.

## What a layout changes (paired differences against S0, same seeds; * = 95% CI excludes 0)

| Layout | Loaded m/day | Empty m/day | Handling cost/day | Lead time h | WIP units | Transporter util. |
|---|---:|---:|---:|---:|---:|---:|
| S0 | 5817 | 4181 | 634.5 | 27.099 | 1858.5 | 0.110 |
| S1 (CRAFT) | -1181* | +288* | -127.5* | -0.003 | -0.25* | -0.003* |
| S3-K1 | -171* | +415* | -17.1* | +0.003 | +0.12* | +0.001* |
| S3-K2 | -1073* | +591* | -115.6* | +0.003 | -0.12* | -0.002* |
| S3-K3 | -1869* | +447* | -203.4* | -0.018* | -0.82* | -0.005* |
| S3-K5 | -2281* | +412* | -238.8* | -0.021* | -0.80* | -0.007* |
| S3-K6 | -2494* | +908* | -271.7* | -0.006 | -0.35 | -0.006* |
| S2 | -2758* | +934* | -300.5* | -0.008 [-0.017, 0.000] | -0.42* | -0.007* |

- **Layouts shorten loaded travel but lengthen empty travel.** The optimization minimizes loaded handling cost only; vehicles then have to reposition further between pickups (+934 m/day for S2, +22% of S0's empty distance). The two effects nearly cancel in time: S2's lead time difference (-0.008 h, about 30 s of 27 h) is not distinguishable from 0, and only S3-K3 and S3-K5 show a significant (but ~1 minute) lead-time reduction. Transport is 11% utilized and a move costs 1 min of load/unload regardless of layout, while lead time is dominated by waiting at D05/D06.
- Transport wait is 0.000 h in every layout: three vehicles never form a queue, so the fleet is not a bottleneck with the dataset values.
- Realized handling cost of S0 is 634.5 per day, below the planned 707.8, because batches queued at D05/D06 do not travel on. S2 realizes 334.1 vs 368.1 planned. Relative savings agree (planned -48%, simulated -47%).
- Throughput and queue time differences are not distinguishable from 0 for any layout.

## Precision (S0, relative CI half-width)
Throughput 0.8%, loaded distance 0.9%, handling cost 1.0%, transporter utilization 1.0%; lead time 7.8%, queue time 10.0%, WIP 9.0%, backlog 10.5% (the latter four depend on the horizon because of the overload).

## Not covered
Smarter dispatch (nearest idle vehicle, parking points), steady-state analysis, validation against real data. The transporter speed and load/unload time are fictitious dataset values, not measurements.
