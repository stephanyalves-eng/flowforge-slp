# Simulation model (Phase 4)

SimPy discrete-event model in `src/flowforge/simulation/` (`model.py`, `experiment.py`). It is kept
separate from the optimization code: it reads only the dataset and a layout id.

## What is modelled (dataset information only)
- **Demand:** Poisson batch arrivals per product; rate = `demand_per_day / batch_size / working_hours_per_day`. The data gives only the mean, so exponential inter-arrival times are the minimal-information choice.
- **Routing:** each batch visits its routing steps in order, starting at the first department (no inbound transport).
- **Processing:** a batch holds one machine unit and then one operator unit (if the department has operators) for `setup + process`, both from the data (deterministic).
- **Rework:** after each processing the step repeats with probability `rework_rate` (geometric number of repeats, no cap).
- **Downtime:** exponential up/down times with the data means `mtbf_h`/`mttr_h`. Repair is non-preemptive: it waits for the running batch and removes the resource's capacity from the department pool.
- **Calendar:** `working_hours_per_day = shifts_per_day x shift_duration_h` and horizon `= working_days_per_month x working_hours_per_day`, both from the plant data. Time counts working hours only; nights are not simulated.
- **Dispatch policy:** `SimOptions.dispatch` (`nearest` default, or `first_idle`) and `SimOptions.parking` (`stay` default, or `home` = p-median waiting points computed from the flows and the layout); see `docs/dispatch-study.md`.
- **Transport:** a batch move needs `ceil(batch size / units_per_trip)` vehicle trips (trip capacity declared on the flow), run in parallel. Each vehicle is a dataset resource (schema 1.2.0) with its own position and failures (MTBF/MTTR, non-preemptive repair). A trip takes the vehicle chosen by the dispatch policy, which drives empty from its last drop-off to the pickup department (routed distance of the layout; none before its first move), then takes `load_unload_min + loaded distance / speed_m_s`. A dataset without speed gives zero-time moves. Each move also records the routed distance and handling cost (`batch size x distance x cost per unit-metre`). `SimOptions` can override the speed/load/unload or add gamma process variability or a rework cap for what-if and verification only.

## Experimental protocol
- Terminating simulation from an empty plant, warm-up 0 h. Warm-up truncation is implemented and tested but not used: the base data is overloaded, so there is no steady state.
- 30 independent replications (seeds from `SeedSequence(base_seed).spawn`), recorded in each `Experiment`; achieved precision is reported.
- Common random numbers: random draws are keyed by product (arrivals, rework, per-batch sub-seed) and by machine (failures), never by event order, so every layout sees the same demand and failures for the same seed.
- 95% Student-t intervals over replication values; paired differences use the same replication seed. Undefined metrics are NaN and excluded (`n` says how many replications were used).

## Metric definitions
- `throughput_units_per_day`: units of batches completed inside the window / working days in the window.
- `lead_time_h_mean`: arrival to completion, batches completed in the window (biased low when a backlog exists; see `batches_in_system_end`).
- `cycle_time_h_mean`: first operation start to completion. `queue_time_h_mean`: waiting for machine and operator summed over steps; `queue_wait_h_mean_<dept>`: per step at one department.
- `wip_units_mean`: time-average units in the system. `machine_utilization_*`: busy share of scheduled time (includes operator waiting while a machine is held). `machine_downtime_share_*`: repair share.
- `loaded_distance_m_per_day` and `handling_cost_per_day`: routed metres and cost of moves started in the window, per working day.
- `offered_load` (not a simulation output): expected utilization if all demand were served, including availability and rework. A value >= 1 means the queue grows for the whole horizon.

## Verification performed
- Hand-calculated isolated-batch lead time (setup, process, two moves, routed distances).
- Rework multiplies process time exactly (cv = 0).
- M/M/1 reference (one machine, exponential service): mean sojourn time, utilization and Little's law within 6% on a long run.
- Availability matches MTBF/(MTBF+MTTR) within 6%.
- Offered load hand calculation, including availability.
- Entity conservation (`arrived = completed + in system`) and capacity limits are checked at the end of every replication; a violation raises an error.
- Event ordering: each batch follows its routing order, with start < end <= next start and completion after the last end.
- Determinism, seed sensitivity, CRN (same demand under different layouts), CI and paired-difference arithmetic.

## Limitations
- Layout time effect depends on fictitious transporter values; one pooled fleet, no vehicle breakdowns; see `docs/parameter-audit.md`.
- Process times are deterministic because the data has point values; failures and demand use exponential/Poisson families for the given means (a convention, not a measurement).
- Machine pools are shared per department, not individual machines; failures take capacity out of the pool.
- Transporters are not modelled in the default model; no buffer limits (no blocking or starvation), FIFO queues, no dispatching rules.
- Calendar compression: nights are not simulated, so failures do not progress overnight.

## Transit time per batch
`transit_time_h_mean` is the mean, over completed batches, of the time spent in the moves between departments (waiting for a vehicle plus travel and load/unload). It is the part of lead time that depends on the layout. It is only defined when transport is timed.
