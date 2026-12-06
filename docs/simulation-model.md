# Simulation model (Phase 4)

SimPy discrete-event model in `src/flowforge/simulation/` (`model.py`, `experiment.py`). It is kept
separate from the optimization code: it reads only the dataset and a layout id.

## What is modelled
- **Demand:** Poisson batch arrivals per product; rate = `demand_per_day / batch_size / working_hours_per_day`.
- **Routing:** each batch visits its routing steps in order, starting at the first department (no inbound transport).
- **Processing:** a batch holds one machine unit and then one operator unit (if the department has operators) for `setup + process`. Process time is gamma distributed with the data mean and a configured CV (`process_time_cv`, placeholder). Setup is deterministic.
- **Rework:** after each step, up to `max_rework_attempts` extra process-time repeats, each with probability `rework_rate` (consecutive).
- **Downtime:** exponential up/down times from `mtbf_h`/`mttr_h`. Repair is non-preemptive: it waits for the running batch and removes the resource's capacity from the department pool.
- **Transport:** a transporter is held for `load_unload_min + routed distance / speed`, then returns empty for `empty_return_factor` x travel time. Routed distance comes from `RoutingNetwork` and the layout. **This is the only channel through which a layout changes performance.**
- **Shift calendar:** simulated time counts working hours only (`working_hours_per_day` = shifts x shift hours). Nights, breaks and shift handover are not modelled.

## Experimental protocol
- Terminating simulation from an empty plant, warm-up 0 h (no steady state is claimed, and none exists when a department is overloaded). Warm-up truncation is implemented and tested but not justified by data, so it is off.
- 30 independent replications (seeds from `SeedSequence(base_seed).spawn`), recorded in each `Experiment`.
- Common random numbers: random draws are keyed by product (arrivals, per-batch process factors, rework) and by machine (failures), never by event order, so every layout sees the same demand and failures for the same seed.
- 95% Student-t intervals over replication values; paired differences use the same replication seed. Undefined metrics are NaN and excluded (the `n` column says how many replications were used).

## Metric definitions
- `throughput_units_per_day`: units of batches completed inside the window / working days in the window.
- `lead_time_h_mean`: arrival to completion, batches completed in the window (biased low when a backlog exists: unfinished batches are excluded; see `batches_in_system_end`).
- `cycle_time_h_mean`: first operation start to completion.
- `queue_time_h_mean`: waiting for machine and operator, summed over steps. `transport_wait_h_mean`: waiting for a transporter, per move.
- `wip_units_mean`: time-average units in the system. `machine_utilization_*`: busy share of scheduled time (includes operator waiting while a machine is held). `machine_downtime_share_*`: repair share.
- `loaded_distance_m_per_day`: metres travelled loaded by transporters per working day. `handling_cost_per_day`: units x distance x `handling_cost_per_unit_m` of the matching flow.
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
- Process variability, transport speed, load/unload time, rework behaviour and failure distributions are **unvalidated placeholders**; the data has no measured times.
- The model is not validated against any real plant; the data is synthetic.
- Transporters are anonymous and served first-come first-served (no dispatching rule), and the model has no congestion, blocking in corridors, battery or forklift positions (the empty return time is an assumed fraction of travel time).
- Machine pools are shared per department, not individual machines; failures take capacity out of the pool.
- No buffer limits, so no blocking or starvation between departments.
- No scheduling rules: queues are FIFO (machines use priority only for repairs).
- Calendar compression: nights are not simulated, so failures do not progress overnight.
