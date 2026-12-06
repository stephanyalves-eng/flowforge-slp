# Simulation report: layouts on FF-SLP-002

> **SYNTHETIC (fictitious) data.** Only dataset information is used: calendar (2 shifts x 8 h = 16 working h/day) and horizon (20 days = 320 h) from the plant data; deterministic process times; Poisson demand, exponential failures (data MTBF/MTTR) and geometric rework. 30 replications, common random numbers, 95% t-intervals, `scripts/run_simulation.py`.

## The plant is overloaded
Offered load (expected demand over available capacity, including failures and rework): **D05 1.28, D06 1.11**; every other department 0.24 to 0.65. Total demand is 1001 units/day; throughput is 842.7 [835.7, 849.6] units/day (84%), and about 89 batches [80, 99] are still in the system at the end. Queue time (21.0 h), lead time (26.9 h) and WIP are products of the 320 h horizon, not steady-state values. This is a property of the data, not of the layout.

## What a layout changes in this model
The dataset has no vehicle speed or handling time, so moves take no time. A layout therefore changes only the routed distance and the handling cost. Paired differences against S0 (same seeds):

| Layout | Loaded distance m/day | Handling cost/day | Throughput, lead time, queue, WIP |
|---|---:|---:|---|
| S0 | 5819 | 634.7 | reference |
| S1 (CRAFT) | -1181 | -127.5 [-129.0, -126.0] | exactly 0 |
| S3-K1 | -172 | -17.2 | exactly 0 |
| S3-K2 | -1074 | -115.7 | exactly 0 |
| S3-K3 | -1870 | -203.4 | exactly 0 |
| S3-K5 | -2282 | -238.9 | exactly 0 |
| S3-K6 | -2495 | -271.8 | exactly 0 |
| S2 | -2759 | -300.6 [-303.2, -298.0] | exactly 0 |

- Realized handling cost of S0 is 634.7 per day, 10% below the planned 707.8, because batches queued at D05/D06 do not travel on. S2 realizes 334.2 vs 368.1 planned. Relative savings agree (planned -48%, simulated -47%).
- Throughput, lead time, queue time and WIP are identical across layouts, by construction: with no transport time in the data, nothing couples layout and time. The zero differences are not a finding about real layouts.

## Precision (S0, relative CI half-width)
Throughput 0.8%, loaded distance 0.9%, handling cost 1.0%; lead time 7.8%, queue time 10.0%, WIP 9.1%, backlog 10.5% (the latter four depend on the horizon because of the overload).

## Not covered
Effects of layout on time (needs a transport speed in the dataset), steady-state analysis, validation against real data.
