# Simulation report: layouts on FF-SLP-002

> **SYNTHETIC (fictitious) data.** Only dataset information is used: calendar (2 shifts x 8 h = 16 working h/day) and horizon (20 days = 320 h) from the plant data; deterministic process times; Poisson demand, exponential failures (data MTBF/MTTR) and geometric rework. 30 replications, common random numbers, 95% t-intervals, `scripts/run_simulation.py`.

## The plant is overloaded
Offered load (expected demand over available capacity, including failures and rework): **D05 1.28, D06 1.11**; every other department 0.24 to 0.65. Total demand is 1001 units/day; throughput is 842.3 [835.4, 849.2] units/day (84%), and about 90 batches [80, 99] are still in the system at the end. Queue time (21.0 h), lead time (27.1 h) and WIP are products of the 320 h horizon, not steady-state values. This is a property of the data, not of the layout.

## Transport model (from the dataset, schema 1.2.0)
Three transporter resources, one per vehicle, each with `speed_m_s` 1.5, `load_unload_min` 1.0 and MTBF/MTTR from the declared ranges (fictitious values, same status as every other dataset value; 0.3% of fleet time down). **A batch move needs `ceil(batch size / units_per_trip)` vehicle trips**, where `units_per_trip` is the trip capacity declared on the flow (HOUSING and CONTROL batches need 2 trips, SENSOR 1); trips run in parallel on separate vehicles. **Dispatch: the idle vehicle nearest to the pickup** (shortest routed empty leg; default since `docs/dispatch-study.md`), and vehicles stay where their last drop-off was. The first move of a vehicle has no empty leg. Dispatch is a structural choice, not a data value; `first_idle` and waiting points remain available as options.

## What a layout changes (paired differences against S0, same seeds; * = 95% CI excludes 0)

| Layout | Loaded m/day | Empty m/day | Handling cost/day | Lead time h | WIP units | Transporter util. |
|---|---:|---:|---:|---:|---:|---:|
| S0 | 9913 | 6356 | 634.6 | 27.108 | 1859.0 | 0.186 |
| S1 (CRAFT) | -2004* | +159* | -127.5* | -0.005 | -0.50* | -0.007* |
| S3-K1 | -291* | +331* | -17.1* | -0.001 | -0.19 | +0.000* |
| S3-K2 | -1820* | +494* | -115.7* | -0.007 | -0.54* | -0.005* |
| S3-K3 (selected) | -3183* | +296* | -203.4* | -0.010 [-0.024, 0.003] | -0.67* | -0.011* |
| S3-K5 | -4006* | +320* | -238.9* | -0.013 | -0.83* | -0.014* |
| S3-K6 | -4192* | +857* | -271.7* | -0.005 | -0.86* | -0.013* |
| S2 | -4640* | +760* | -300.5* | -0.010 [-0.023, 0.003] | -0.93* | -0.015* |

- **Layouts shorten loaded travel by far more than they lengthen empty travel** (S2: -4640 loaded vs +760 empty m/day; with the earlier first-idle dispatch the empty increase was +1713). Lead time differences are at most 0.013 h (under 1 minute of 27 h) and none is significant at 30 replications: transport is 19% utilized with a 1 min load/unload per trip regardless of layout, while lead time is dominated by waiting at D05/D06. The layout effect on time is real in sign (all negative) but below the simulation's resolution, except at the stable-capacity step of `docs/bottleneck-and-s4-report.md` where it is significant (-0.019 h).
- Transport wait is about 0.001 h in every layout: three vehicles never form a queue, so the fleet is not a bottleneck with the dataset values.
- Realized handling cost of S0 is 634.6 per day, below the planned 707.8, because batches queued at D05/D06 do not travel on. S2 realizes 334.1 vs 368.1 planned. Relative savings agree (planned -48%, simulated -47%).
- Throughput differences are within +-0.2 units/day of 842 and not significant.

See `docs/transport-study.md` (empty-leg estimate) and `docs/dispatch-study.md` (policies).

## Precision (S0, relative CI half-width)
Throughput 0.8%, loaded distance 0.9%, handling cost 1.0%, transporter utilization 1.0%; lead time 7.8%, queue time 10.0%, WIP 9.0%, backlog 10.5% (the latter four depend on the horizon because of the overload).

## Not covered
Dispatch optimization beyond nearest-vehicle, steady-state analysis, validation against real data. The transporter speed and load/unload time are fictitious dataset values, not measurements.
