# Simulation report: layouts on FF-SLP-002

> **SYNTHETIC (fictitious) data.** Only dataset information is used: calendar (2 shifts x 8 h = 16 working h/day) and horizon (20 days = 320 h) from the plant data; deterministic process times; Poisson demand, exponential failures (data MTBF/MTTR) and geometric rework. 30 replications, common random numbers, 95% t-intervals, `scripts/run_simulation.py`.

## The plant is overloaded
Offered load (expected demand over available capacity, including failures and rework): **D05 1.28, D06 1.11**; every other department 0.24 to 0.65. Total demand is 1001 units/day; throughput is 842.3 [835.3, 849.2] units/day (84%), and about 90 batches [80, 99] are still in the system at the end. Queue time (21.0 h), lead time (27.1 h) and WIP are products of the 320 h horizon, not steady-state values. This is a property of the data, not of the layout.

## Transport model (from the dataset)
The transporter resource of the dataset (schema 1.1.0) carries `speed_m_s` = 1.5 and `load_unload_min` = 1.0 per move (fictitious values, same status as every other dataset value) and `capacity` = 3 vehicles. Each move seizes one vehicle, takes `load/unload + routed distance / speed`, and the vehicle returns empty over the same distance (structural round trip). Layout therefore reaches time metrics through distance / speed.

## What a layout changes (paired differences against S0, same seeds)

| Layout | Loaded distance m/day | Handling cost/day | Lead time h | WIP units | Transporter utilization |
|---|---:|---:|---:|---:|---:|
| S0 | 5817 | 634.6 | 27.074 | 1857.2 | 0.117 |
| S1 (CRAFT) | -1181 | -127.5* | -0.006* | -0.29* | -0.009* |
| S3-K1 | -171 | -17.1* | -0.001 | -0.02 | -0.001* |
| S3-K2 | -1073 | -115.6* | -0.005* | -0.28* | -0.008* |
| S3-K3 | -1869 | -203.3* | -0.014* | -0.69* | -0.014* |
| S3-K5 | -2281 | -238.8* | -0.017* | -0.82* | -0.018* |
| S3-K6 | -2495 | -271.7* | -0.016* | -0.83* | -0.019* |
| S2 | -2758 | -300.5* [-303.1, -297.9] | -0.013* [-0.023, -0.003] | -0.93* | -0.021* |

(* = 95% paired CI excludes 0.) Throughput and queue time differences are not distinguishable from 0 for any layout.

- The layout now changes time, but the effect is small: S2 shortens mean lead time by 0.013 h (about 47 s) out of 27 h. Transport is only 12% utilized and a move costs seconds of travel plus 1 min of load/unload (the same for every layout), while lead time is dominated by waiting at D05/D06. The effect of a layout on time is analytic: Delta lead time = (moves on the path x 2 x Delta distance) / speed for an isolated batch (unit test), and it is invisible next to queueing in an overloaded plant.
- Transport wait is 0.000 h in every layout: three vehicles never form a queue at this speed. No transporter bottleneck exists with the dataset values.
- Realized handling cost of S0 is 634.6 per day, below the planned 707.8, because batches queued at D05/D06 do not travel on. S2 realizes 334.1 vs 368.1 planned. Relative savings agree (planned -48%, simulated -47%).

## Precision (S0, relative CI half-width)
Throughput 0.8%, loaded distance 0.9%, handling cost 1.0%, transporter utilization 1.0%; lead time 7.8%, queue time 10.0%, WIP 9.0%, backlog 10.5% (the latter four depend on the horizon because of the overload).

## Not covered
Transporter breakdowns and per-vehicle routing (a single pooled fleet is modelled), steady-state analysis, validation against real data. The transporter speed and load/unload time are fictitious dataset values, not measurements.
