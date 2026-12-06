"""SimPy discrete-event model of the plant for one layout, built only from dataset information.

Model (assumptions and limits are listed in docs/simulation-model.md):

* Product batches arrive as a Poisson process (rate = demand/day / batch size / working hours
  per day) at the first department of their routing. The data gives only the mean demand, so the
  exponential inter-arrival family is the minimal-information choice.
* A batch visits its routing steps in order. At each step it seizes one unit of the
  department's machine pool, then one operator (if the department has operators), and holds
  both for ``setup + process`` time, with the process time given by the data (deterministic).
* Rework: after each processing the step is repeated with probability ``rework_rate`` (geometric
  number of repeats; data only).
* Machines fail with exponential up/down times whose means are ``mtbf_h`` and ``mttr_h`` (data
  gives only the means). A repair waits for the running batch and removes ``capacity`` units.
* Working calendar and horizon come from the plant data (shifts, shift hours, working days).
  Simulated time counts working hours only.
* Transport: a batch move needs ``ceil(batch size / units_per_trip)`` vehicle trips (the trip
  capacity declared on the flow, carried in parallel). Each vehicle is a separate resource of the
  data with its own position and failures (MTBF/MTTR, non-preemptive repair). A trip takes the
  vehicle chosen by the dispatch policy (``first_idle`` or ``nearest`` to the pickup), which first
  drives empty from its last drop-off department to the pickup department (routed distance of
  the layout; no empty leg for a vehicle that has not moved yet), then ``load_unload + loaded
  routed distance / speed``. Speed and load/unload come from the transporter resources of the
  dataset (schema 1.1.0+); a dataset without speed gives zero-time moves. Each move
  also records the routed distance and the handling cost (``batch size x distance x cost per
  unit-metre`` from the flows). ``SimOptions`` can override the dataset values for what-if work.

Common random numbers: every random draw comes from a stream keyed by the product (arrivals,
rework, per-batch sub-seed) or by the machine (failures), never by event order, so the same seed
gives the same demand and failures under any layout.
"""

from __future__ import annotations

import itertools
import math
import zlib
from collections.abc import Generator
from dataclasses import dataclass, field, replace

import numpy as np
import simpy

from flowforge.core.config import SimulationConfig
from flowforge.core.schemas import FlowForgeDataset, ResourceType
from flowforge.geometry.layout import layout_slots
from flowforge.geometry.routing import RoutingNetwork

MIN_PER_H = 60.0


@dataclass(frozen=True)
class SimOptions:
    """Optional what-if switches. All defaults mean 'only what the data contains'."""

    process_time_cv: float = 0.0  # gamma CV of process time; 0 = deterministic (data)
    dispatch: str = "nearest"  # "nearest" (shortest empty leg) or "first_idle"
    queue: str = "fifo"  # waiting trips: "fifo" or "nearest" (pickup closest to the freed vehicle)
    parking: str = "stay"  # "stay" where the last drop-off was, or "home" (waiting point)
    transport_speed_m_s: float | None = None  # None: use the dataset's transporter speed
    load_unload_min: float | None = None  # None: use the dataset's value
    max_rework_attempts: int | None = None  # None: unbounded geometric (needs rate < 1)


@dataclass(frozen=True)
class StepSpec:
    department_id: str
    setup_h: float
    process_h: float  # per batch (process_time_min_per_unit * batch size)
    rework_rate: float


@dataclass(frozen=True)
class ProductSpec:
    product_id: str
    batch_size: int
    arrival_rate_per_h: float
    steps: tuple[StepSpec, ...]


@dataclass(frozen=True)
class FailureSpec:
    resource_id: str
    department_id: str
    capacity: int
    mtbf_h: float
    mttr_h: float


@dataclass(frozen=True)
class SimInputs:
    layout_id: str
    products: tuple[ProductSpec, ...]
    machine_capacity: dict[str, int]
    operator_capacity: dict[str, int]
    failures: tuple[FailureSpec, ...]
    transporters: int  # number of vehicles
    vehicle_ids: tuple[str, ...]
    vehicle_homes: tuple[str, ...]  # waiting point of each vehicle (p-median of the layout)
    vehicle_failures: tuple[FailureSpec, ...]  # department_id is "" for vehicles
    dept_distance_m: dict[tuple[str, str], float]  # all routed department pairs (empty legs)
    distance_m: dict[tuple[str, str], float]  # department pair -> routed metres
    move_cost_per_unit_m: dict[tuple[str, str, str], float]  # (product, from, to)
    trips_per_move: dict[tuple[str, str, str], int]  # vehicle trips needed to move one batch
    working_hours_per_day: float
    horizon_h: float
    options: SimOptions


def build_sim_inputs(
    ds: FlowForgeDataset,
    layout_id: str,
    cfg: SimulationConfig,
    routing: RoutingNetwork | None = None,
    options: SimOptions | None = None,
) -> SimInputs:
    """Translate the dataset and a layout into simulation inputs; fail loudly if inconsistent."""
    opts = options or SimOptions()
    if opts.queue not in ("fifo", "nearest"):
        raise ValueError(f"unknown queue rule {opts.queue!r}")
    if opts.dispatch not in ("first_idle", "nearest"):
        raise ValueError(f"unknown dispatch policy {opts.dispatch!r}")
    if opts.parking not in ("stay", "home"):
        raise ValueError(f"unknown parking policy {opts.parking!r}")
    net = routing or RoutingNetwork(ds.plant, ds.slots)
    placed = layout_slots(ds, layout_id)
    plant = ds.plant
    hours_per_day = cfg.working_hours_per_day or plant.shifts_per_day * plant.shift_duration_h
    horizon = cfg.horizon_h or plant.working_days_per_month * hours_per_day

    products: list[ProductSpec] = []
    for p in sorted(ds.products, key=lambda x: x.product_id):
        route = sorted(
            (r for r in ds.routing if r.product_id == p.product_id),
            key=lambda r: r.operation_sequence,
        )
        if not route:
            raise ValueError(f"product {p.product_id} has no routing")
        if opts.max_rework_attempts is None and any(r.rework_rate >= 1.0 for r in route):
            raise ValueError("rework_rate must be < 1 without a rework attempt cap")
        steps = tuple(
            StepSpec(
                r.department_id,
                r.setup_time_min_per_batch / MIN_PER_H,
                r.process_time_min_per_unit * p.batch_size_units / MIN_PER_H,
                r.rework_rate,
            )
            for r in route
        )
        rate = p.demand_per_day / p.batch_size_units / hours_per_day
        products.append(ProductSpec(p.product_id, p.batch_size_units, rate, steps))

    machine_cap: dict[str, int] = {}
    operator_cap: dict[str, int] = {}
    failures: list[FailureSpec] = []
    transporters = 0
    vehicle_failures: list[FailureSpec] = []
    vehicle_ids: list[str] = []
    speeds: set[float] = set()
    loads: set[float] = set()
    for r in ds.resources:
        if r.resource_type is ResourceType.MACHINE and r.department_id is not None:
            machine_cap[r.department_id] = machine_cap.get(r.department_id, 0) + r.capacity
            if r.mtbf_h is not None and r.mttr_h is not None:
                failures.append(
                    FailureSpec(r.resource_id, r.department_id, r.capacity, r.mtbf_h, r.mttr_h)
                )
        elif r.resource_type is ResourceType.OPERATOR and r.department_id is not None:
            operator_cap[r.department_id] = operator_cap.get(r.department_id, 0) + r.capacity
        elif r.resource_type is ResourceType.TRANSPORTER:
            transporters += r.capacity
            vehicle_ids += (
                [r.resource_id]
                if r.capacity == 1
                else [f"{r.resource_id}#{k + 1}" for k in range(r.capacity)]
            )
            if r.mtbf_h is not None and r.mttr_h is not None:
                vehicle_failures.append(FailureSpec(r.resource_id, "", 1, r.mtbf_h, r.mttr_h))
            if r.speed_m_s is not None:
                speeds.add(r.speed_m_s)
            if r.load_unload_min is not None:
                loads.add(r.load_unload_min)
    if len(speeds) > 1 or len(loads) > 1:
        raise ValueError("transporters with different speeds/load times are not supported")
    speed = (
        opts.transport_speed_m_s
        if opts.transport_speed_m_s is not None
        else next(iter(speeds), None)
    )
    if speed is not None and transporters < 1:
        raise ValueError("a transport time model needs at least one transporter in the data")
    load_min = opts.load_unload_min if opts.load_unload_min is not None else next(iter(loads), 0.0)
    opts = replace(
        opts,
        transport_speed_m_s=speed,
        load_unload_min=load_min,
    )

    flow_cost = {(f.product_id, f.from_id, f.to_id): f.handling_cost_per_unit_m for f in ds.flows}
    flow_cap = {(f.product_id, f.from_id, f.to_id): f.units_per_trip for f in ds.flows}
    trips: dict[tuple[str, str, str], int] = {}
    dist: dict[tuple[str, str], float] = {}
    for spec in products:
        for a, b in zip(spec.steps, spec.steps[1:], strict=False):
            if a.department_id not in machine_cap or b.department_id not in machine_cap:
                raise ValueError(f"{spec.product_id}: department without machines in routing")
            key = (spec.product_id, a.department_id, b.department_id)
            if key not in flow_cost:
                raise ValueError(f"routing transition {key} has no flow record")
            d = net.distance_m(placed[a.department_id].slot_id, placed[b.department_id].slot_id)
            if not math.isfinite(d):
                raise ValueError(f"no route between {a.department_id} and {b.department_id}")
            dist[a.department_id, b.department_id] = d
            trips[key] = max(1, math.ceil(spec.batch_size / flow_cap[key] - 1e-9))
    used = sorted({st.department_id for spec in products for st in spec.steps})
    dept_dist: dict[tuple[str, str], float] = {}
    if speed is not None:
        for x in used:
            for y in used:
                if x == y:
                    continue
                d = net.distance_m(placed[x].slot_id, placed[y].slot_id)
                if not math.isfinite(d):
                    raise ValueError(f"no route between {x} and {y}")
                dept_dist[x, y] = d
    return SimInputs(
        layout_id=layout_id,
        products=tuple(products),
        machine_capacity=machine_cap,
        operator_capacity=operator_cap,
        failures=tuple(failures),
        transporters=transporters,
        vehicle_ids=tuple(vehicle_ids),
        vehicle_homes=_waiting_points(ds, used, len(vehicle_ids), dept_dist),
        vehicle_failures=tuple(vehicle_failures),
        dept_distance_m=dept_dist,
        distance_m=dist,
        move_cost_per_unit_m=flow_cost,
        trips_per_move=trips,
        working_hours_per_day=hours_per_day,
        horizon_h=horizon,
        options=opts,
    )


def _waiting_points(
    ds: FlowForgeDataset,
    used: list[str],
    n_vehicles: int,
    dept_dist: dict[tuple[str, str], float],
) -> tuple[str, ...]:
    """Waiting points from the data: the k departments (k = number of vehicles) that minimize the
    expected empty distance to the next pickup, ``sum_a out_a * min_h D(h, a)`` (p-median), with
    ``out_a`` the trips per day leaving department ``a`` in the flows and ``D`` the routed
    distance of the layout. Brute force over the departments (at most a few hundred subsets)."""
    if not dept_dist or not used or n_vehicles < 1:
        return ()
    out: dict[str, float] = {d: 0.0 for d in used}
    for fl in ds.flows:
        if fl.from_id in out:
            out[fl.from_id] += fl.trips_per_day

    def dist(h: str, a: str) -> float:
        return 0.0 if h == a else dept_dist[h, a]

    k = min(n_vehicles, len(used))
    best = min(
        itertools.combinations(sorted(used), k),
        key=lambda hs: (sum(out[a] * min(dist(h, a) for h in hs) for a in used), hs),
    )
    return tuple(best[v % len(best)] for v in range(n_vehicles))


def expected_attempts(rework_rate: float, cap: int | None) -> float:
    """Expected number of processing attempts per step (1 + expected rework repeats)."""
    if cap is None:
        return 1.0 / (1.0 - rework_rate)
    return 1.0 + sum(rework_rate**k for k in range(1, cap + 1))


def offered_load(inputs: SimInputs) -> dict[str, float]:
    """Expected machine utilization per department if all demand were served.

    Includes availability losses and rework. A value >= 1 means demand exceeds capacity: the
    queue then grows without bound and steady-state metrics are meaningless.
    """
    work_h: dict[str, float] = {}
    for p in inputs.products:
        for s in p.steps:
            attempts = expected_attempts(s.rework_rate, inputs.options.max_rework_attempts)
            work_h[s.department_id] = work_h.get(s.department_id, 0.0) + p.arrival_rate_per_h * (
                s.setup_h + s.process_h * attempts
            )
    down: dict[str, float] = {}
    for f in inputs.failures:
        down[f.department_id] = down.get(f.department_id, 0.0) + f.capacity * (
            f.mttr_h / (f.mtbf_h + f.mttr_h)
        )
    out = {}
    for d, w in work_h.items():
        cap = inputs.machine_capacity[d] - down.get(d, 0.0)
        out[d] = w / cap if cap > 0 else math.inf
    return out


@dataclass
class BatchTrace:
    batch_id: int
    product_id: str
    arrival_h: float
    steps: list[tuple[str, float, float]] = field(default_factory=list)  # dept, start, end
    completion_h: float | None = None


@dataclass
class ReplicationOutput:
    metrics: dict[str, float]
    arrived_batches: int
    completed_batches: int
    in_system_end: int
    max_in_use: dict[str, int]
    capacities: dict[str, int]
    traces: list[BatchTrace] | None


class _Window:
    """Accumulates busy time clipped to [t0, t1]."""

    def __init__(self, t0: float, t1: float) -> None:
        self.t0, self.t1, self.total = t0, t1, 0.0

    def add(self, start: float, end: float, units: float = 1.0) -> None:
        a, b = max(start, self.t0), min(end, self.t1)
        if b > a:
            self.total += (b - a) * units


def stream(seed: int, name: str) -> np.random.Generator:
    """Deterministic named random stream: independent of layout and event order."""
    return np.random.default_rng(np.random.SeedSequence([seed, zlib.crc32(name.encode())]))


def _rework_count(u: float, rate: float, cap: int | None) -> int:
    """Number of repeats with P(N >= k) = rate**k, from one uniform draw."""
    if rate <= 0.0:
        return 0
    if rate >= 1.0:
        return cap if cap is not None else 0
    n = math.floor(math.log(1.0 - u) / math.log(rate))
    return min(n, cap) if cap is not None else n


def simulate_replication(
    inputs: SimInputs, cfg: SimulationConfig, seed: int, trace: bool = False
) -> ReplicationOutput:
    env = simpy.Environment()
    horizon, warmup = inputs.horizon_h, cfg.warmup_h
    opts = inputs.options
    if warmup >= horizon:
        raise ValueError("warmup_h must be smaller than horizon_h")
    window_h = horizon - warmup
    hours_per_day = inputs.working_hours_per_day

    machines = {
        d: simpy.PriorityResource(env, capacity=c) for d, c in inputs.machine_capacity.items()
    }
    operators = {d: simpy.Resource(env, capacity=c) for d, c in inputs.operator_capacity.items()}
    timed_transport = opts.transport_speed_m_s is not None
    vehicle_ids = list(inputs.vehicle_ids)
    n_vehicles = len(vehicle_ids)
    idle: list[str] = list(vehicle_ids)
    waiting: list[tuple[str | None, simpy.Event, str | None]] = []  # (vehicle|None, grant, pickup)
    homes = dict(zip(vehicle_ids, inputs.vehicle_homes, strict=False))
    go_home = opts.parking == "home"
    vehicle_at: dict[str, str | None] = {
        vid: (homes.get(vid) if go_home else None) for vid in vehicle_ids
    }
    in_use = {"n": 0}

    machine_busy = {d: _Window(warmup, horizon) for d in machines}
    operator_busy = {d: _Window(warmup, horizon) for d in operators}
    machine_down = {d: _Window(warmup, horizon) for d in machines}
    transport_busy = _Window(warmup, horizon)
    transport_down = _Window(warmup, horizon)
    max_in_use: dict[str, int] = {f"machine:{d}": 0 for d in machines}
    max_in_use.update({f"operator:{d}": 0 for d in operators})
    max_in_use["transporter"] = 0
    capacities = {f"machine:{d}": c for d, c in inputs.machine_capacity.items()}
    capacities.update({f"operator:{d}": c for d, c in inputs.operator_capacity.items()})
    capacities["transporter"] = max(n_vehicles, 1)

    state = {"arrived": 0, "completed": 0, "wip_units": 0.0}
    wip_area = {"area": 0.0, "last_t": 0.0}
    lead: list[float] = []
    cycle: list[float] = []
    queue_wait: list[float] = []
    dept_wait: dict[str, list[float]] = {d: [] for d in machines}
    transport_wait: list[float] = []
    transit: list[float] = []
    completed_units = {"units": 0.0}
    moved = {"m": 0.0, "cost": 0.0, "empty": 0.0}
    traces: list[BatchTrace] = []

    def wip_change(delta_units: float) -> None:
        t = env.now
        a, b = max(wip_area["last_t"], warmup), min(t, horizon)
        if b > a:
            wip_area["area"] += state["wip_units"] * (b - a)
        wip_area["last_t"] = t
        state["wip_units"] += delta_units

    def failure_process(f: FailureSpec) -> Generator[simpy.Event, None, None]:
        rng = stream(seed, f"failure:{f.resource_id}")
        pool = machines[f.department_id]
        while True:
            yield env.timeout(float(rng.exponential(f.mtbf_h)))
            reqs = [pool.request(priority=-1) for _ in range(f.capacity)]
            yield env.all_of(reqs)
            start = env.now
            yield env.timeout(float(rng.exponential(f.mttr_h)))
            machine_down[f.department_id].add(start, env.now, f.capacity)
            for r in reqs:
                pool.release(r)

    def move(product: ProductSpec, a: str, b: str) -> Generator[simpy.Event, None, None]:
        """Move one batch as ``ceil(batch / units_per_trip)`` parallel vehicle trips (flow data)."""
        dist = inputs.distance_m[a, b]
        n_trips = inputs.trips_per_move[product.product_id, a, b]
        if env.now >= warmup:
            moved["m"] += dist * n_trips
            moved["cost"] += (
                product.batch_size * dist * inputs.move_cost_per_unit_m[product.product_id, a, b]
            )
        if not timed_transport:
            return
        trip_procs = [env.process(one_trip(a, b, dist)) for _ in range(n_trips)]
        yield env.all_of(trip_procs)

    def empty_to(vid: str, a: str) -> float:
        where = vehicle_at[vid]
        return 0.0 if where is None or where == a else inputs.dept_distance_m[where, a]

    def acquire(a: str) -> Generator[simpy.Event, None, str]:
        if idle:
            vid = (
                idle[0]
                if opts.dispatch == "first_idle"
                else min(idle, key=lambda v: empty_to(v, a))
            )
            idle.remove(vid)
            return vid
        grant = env.event()
        waiting.append((None, grant, a))
        got = yield grant
        return str(got)

    def release(vid: str) -> None:
        eligible = [k for k, (only, _, _) in enumerate(waiting) if only is None or only == vid]
        if eligible:
            k = eligible[0]
            if opts.queue == "nearest" and waiting[k][0] is None:  # repairs keep their priority
                k = min(
                    (j for j in eligible if waiting[j][0] is None),
                    key=lambda j: empty_to(vid, str(waiting[j][2])),
                )
            _, grant, _ = waiting.pop(k)
            grant.succeed(vid)
            return
        idle.append(vid)

    def one_trip(a: str, b: str, dist: float) -> Generator[simpy.Event, None, None]:
        assert opts.transport_speed_m_s is not None and opts.load_unload_min is not None
        speed = opts.transport_speed_m_s
        requested = env.now
        vid = yield from acquire(a)
        in_use["n"] += 1
        max_in_use["transporter"] = max(max_in_use["transporter"], in_use["n"])
        transport_wait.append(env.now - requested)
        start = env.now
        empty = empty_to(vid, a)
        if env.now >= warmup:
            moved["empty"] += empty
        yield env.timeout((empty + dist) / speed / 3600.0 + opts.load_unload_min / MIN_PER_H)
        vehicle_at[vid] = b
        home = homes.get(vid)
        if go_home and not waiting and home is not None and home != b:
            back = inputs.dept_distance_m[b, home]  # nobody is waiting: return to the waiting point
            if env.now >= warmup:
                moved["empty"] += back
            yield env.timeout(back / speed / 3600.0)
            vehicle_at[vid] = home
        transport_busy.add(start, env.now)
        in_use["n"] -= 1
        release(vid)

    def vehicle_failure_process(vid: str, f: FailureSpec) -> Generator[simpy.Event, None, None]:
        rng = stream(seed, f"failure:{f.resource_id}")
        while True:
            yield env.timeout(float(rng.exponential(f.mtbf_h)))
            if vid in idle:
                idle.remove(vid)
            else:
                grant = env.event()
                waiting.insert(0, (vid, grant, None))  # repairs go before queued trips
                yield grant
            start = env.now
            yield env.timeout(float(rng.exponential(f.mttr_h)))
            transport_down.add(start, env.now)
            release(vid)

    def batch_process(
        bid: int,
        product: ProductSpec,
        reworks: list[int],
        sub_seed: int,
        arrival: float,
    ) -> Generator[simpy.Event, None, None]:
        tr = BatchTrace(bid, product.product_id, arrival) if trace else None
        sub = np.random.default_rng(sub_seed)
        cv = opts.process_time_cv
        first_start: float | None = None
        waited = 0.0
        in_transit = 0.0
        for idx, step in enumerate(product.steps):
            if idx > 0:
                moved_at = env.now
                yield from move(product, product.steps[idx - 1].department_id, step.department_id)
                in_transit += env.now - moved_at
            d = step.department_id
            asked = env.now
            mreq = machines[d].request(priority=0)
            yield mreq
            max_in_use[f"machine:{d}"] = max(max_in_use[f"machine:{d}"], machines[d].count)
            m_start = env.now
            oreq = None
            if d in operators:
                oreq = operators[d].request()
                yield oreq
                max_in_use[f"operator:{d}"] = max(max_in_use[f"operator:{d}"], operators[d].count)
            o_start = env.now
            waited += o_start - asked
            if o_start >= warmup:
                dept_wait[d].append(o_start - asked)
            if first_start is None:
                first_start = o_start
            attempts = 1 + reworks[idx]
            if cv > 0:
                factor = float(sub.gamma(1.0 / cv**2, cv**2, size=attempts).sum())
            else:
                factor = float(attempts)
            yield env.timeout(step.setup_h + step.process_h * factor)
            end = env.now
            machine_busy[d].add(m_start, end)
            if oreq is not None:
                operator_busy[d].add(o_start, end)
                operators[d].release(oreq)
            machines[d].release(mreq)
            if tr is not None:
                tr.steps.append((d, o_start, end))
        state["completed"] += 1
        wip_change(-float(product.batch_size))
        if tr is not None:
            tr.completion_h = env.now
            traces.append(tr)
        if warmup <= env.now <= horizon:
            lead.append(env.now - arrival)
            cycle.append(env.now - (first_start if first_start is not None else arrival))
            queue_wait.append(waited)
            transit.append(in_transit)
            completed_units["units"] += product.batch_size

    def arrivals(product: ProductSpec) -> Generator[simpy.Event, None, None]:
        rng = stream(seed, f"arrivals:{product.product_id}")
        n_steps = len(product.steps)
        while True:
            yield env.timeout(float(rng.exponential(1.0 / product.arrival_rate_per_h)))
            u = rng.random(size=n_steps)
            sub_seed = int(rng.integers(0, 2**62))
            reworks = [
                _rework_count(float(u[i]), s.rework_rate, opts.max_rework_attempts)
                for i, s in enumerate(product.steps)
            ]
            state["arrived"] += 1
            wip_change(float(product.batch_size))
            env.process(batch_process(int(state["arrived"]), product, reworks, sub_seed, env.now))

    for p in inputs.products:
        env.process(arrivals(p))
    for f in inputs.failures:
        env.process(failure_process(f))
    if timed_transport:
        for f in inputs.vehicle_failures:
            env.process(vehicle_failure_process(f.resource_id, f))
    env.run(until=horizon)
    wip_change(0.0)  # close the integral at the horizon

    days = window_h / hours_per_day
    nan = math.nan
    metrics: dict[str, float] = {
        "throughput_units_per_day": completed_units["units"] / days,
        "completed_batches_in_window": float(len(lead)),
        "wip_units_mean": wip_area["area"] / window_h,
        "batches_in_system_end": float(state["arrived"] - state["completed"]),
        "loaded_distance_m_per_day": moved["m"] / days,
        "handling_cost_per_day": moved["cost"] / days,
        "lead_time_h_mean": float(np.mean(lead)) if lead else nan,
        "cycle_time_h_mean": float(np.mean(cycle)) if cycle else nan,
        "queue_time_h_mean": float(np.mean(queue_wait)) if queue_wait else nan,
    }
    if timed_transport:
        fleet_h = window_h * max(n_vehicles, 1)
        metrics["transporter_utilization"] = transport_busy.total / fleet_h
        metrics["transporter_downtime_share"] = transport_down.total / fleet_h
        metrics["empty_distance_m_per_day"] = moved["empty"] / days
        metrics["transport_wait_h_mean"] = float(np.mean(transport_wait)) if transport_wait else nan
        metrics["transit_time_h_mean"] = float(np.mean(transit)) if transit else nan
        metrics["transport_wait_share"] = (
            float(np.mean([w > 1e-9 for w in transport_wait])) if transport_wait else nan
        )
    for d, w in machine_busy.items():
        metrics[f"machine_utilization_{d}"] = w.total / (window_h * inputs.machine_capacity[d])
        metrics[f"machine_downtime_share_{d}"] = machine_down[d].total / (
            window_h * inputs.machine_capacity[d]
        )
    for d, waits in dept_wait.items():
        metrics[f"queue_wait_h_mean_{d}"] = float(np.mean(waits)) if waits else nan
    for d, w in operator_busy.items():
        metrics[f"operator_utilization_{d}"] = w.total / (window_h * inputs.operator_capacity[d])

    out = ReplicationOutput(
        metrics=metrics,
        arrived_batches=int(state["arrived"]),
        completed_batches=int(state["completed"]),
        in_system_end=int(state["arrived"] - state["completed"]),
        max_in_use=max_in_use,
        capacities=capacities,
        traces=traces if trace else None,
    )
    check_invariants(out)
    return out


def check_invariants(out: ReplicationOutput) -> None:
    """Entity conservation and capacity limits; raises instead of reporting wrong results."""
    if out.arrived_batches != out.completed_batches + out.in_system_end:
        raise RuntimeError("entity conservation violated")
    if out.in_system_end < 0:
        raise RuntimeError("negative number of batches in system")
    for name, used in out.max_in_use.items():
        if used > out.capacities[name]:
            raise RuntimeError(f"capacity exceeded at {name}: {used} > {out.capacities[name]}")
