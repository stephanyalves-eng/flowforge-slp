"""SimPy discrete-event model of the plant for one layout.

Model (all assumptions listed in docs/simulation-model.md):

* Product batches arrive as a Poisson process (rate = demand/day / batch size / working hours
  per day) at the first department of their routing.
* A batch visits its routing steps in order. At each step it seizes one unit of the
  department's machine pool, then one operator (if the department has operators), and holds
  both for ``setup + process`` time. Process time is gamma distributed (mean from the data,
  coefficient of variation from the config); each rework attempt repeats the process time.
* Machines fail with exponential up/down times (``mtbf_h``/``mttr_h``). A repair waits for the
  current batch to finish (non-preemptive) and removes ``capacity`` units from the pool.
* Between departments a batch seizes a transporter for ``load/unload + routed distance / speed``.
  The transporter then returns empty for ``empty_return_factor`` times the travel time.
  Distances come from the layout through ``RoutingNetwork``: this is the only link between the
  layout and the simulated performance.
* Time counts working hours only; nights and breaks are not simulated.

Common random numbers: every batch's random draws (gamma factors, rework counts, inter-arrival
times) come from a stream keyed by the product, and failure times from a stream keyed by the
machine, so the same seed reproduces the same demand and failures under any layout.
"""

from __future__ import annotations

import math
import zlib
from collections.abc import Generator
from dataclasses import dataclass, field

import numpy as np
import simpy

from flowforge.core.config import SimulationConfig
from flowforge.core.schemas import FlowForgeDataset, ResourceType
from flowforge.geometry.layout import layout_slots
from flowforge.geometry.routing import RoutingNetwork

MIN_PER_H = 60.0


@dataclass(frozen=True)
class StepSpec:
    department_id: str
    setup_h: float
    process_h: float  # mean per batch (process_time_min_per_unit * batch size)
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
    transporters: int
    distance_m: dict[tuple[str, str], float]  # department pair -> routed metres (both orders)
    move_cost_per_unit_m: dict[tuple[str, str, str], float]  # (product, from, to)


def build_sim_inputs(
    ds: FlowForgeDataset,
    layout_id: str,
    cfg: SimulationConfig,
    routing: RoutingNetwork | None = None,
) -> SimInputs:
    """Translate the dataset and a layout into simulation inputs; fail loudly if inconsistent."""
    net = routing or RoutingNetwork(ds.plant, ds.slots)
    placed = layout_slots(ds, layout_id)
    products: list[ProductSpec] = []
    for p in sorted(ds.products, key=lambda x: x.product_id):
        route = sorted(
            (r for r in ds.routing if r.product_id == p.product_id),
            key=lambda r: r.operation_sequence,
        )
        if not route:
            raise ValueError(f"product {p.product_id} has no routing")
        steps = tuple(
            StepSpec(
                r.department_id,
                r.setup_time_min_per_batch / MIN_PER_H,
                r.process_time_min_per_unit * p.batch_size_units / MIN_PER_H,
                r.rework_rate,
            )
            for r in route
        )
        rate = p.demand_per_day / p.batch_size_units / cfg.working_hours_per_day
        products.append(ProductSpec(p.product_id, p.batch_size_units, rate, steps))

    machine_cap: dict[str, int] = {}
    operator_cap: dict[str, int] = {}
    failures: list[FailureSpec] = []
    transporters = 0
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
    if transporters < 1:
        raise ValueError("the dataset has no transporter")

    flow_cost = {(f.product_id, f.from_id, f.to_id): f.handling_cost_per_unit_m for f in ds.flows}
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
    return SimInputs(
        layout_id=layout_id,
        products=tuple(products),
        machine_capacity=machine_cap,
        operator_capacity=operator_cap,
        failures=tuple(failures),
        transporters=transporters,
        distance_m=dist,
        move_cost_per_unit_m=flow_cost,
    )


def offered_load(inputs: SimInputs, cfg: SimulationConfig) -> dict[str, float]:
    """Expected machine utilization per department if all demand were served.

    Includes availability losses and rework. A value >= 1 means demand exceeds capacity: the
    queue then grows without bound and steady-state metrics are meaningless.
    """
    work_h: dict[str, float] = {}
    for p in inputs.products:
        for s in p.steps:
            attempts = 1.0 + sum(s.rework_rate**k for k in range(1, cfg.max_rework_attempts + 1))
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


def simulate_replication(
    inputs: SimInputs, cfg: SimulationConfig, seed: int, trace: bool = False
) -> ReplicationOutput:
    env = simpy.Environment()
    horizon, warmup = cfg.horizon_h, cfg.warmup_h
    if warmup >= horizon:
        raise ValueError("warmup_h must be smaller than horizon_h")
    window_h = horizon - warmup

    machines = {
        d: simpy.PriorityResource(env, capacity=c) for d, c in inputs.machine_capacity.items()
    }
    operators = {d: simpy.Resource(env, capacity=c) for d, c in inputs.operator_capacity.items()}
    transport = simpy.Resource(env, capacity=inputs.transporters)

    machine_busy = {d: _Window(warmup, horizon) for d in machines}
    operator_busy = {d: _Window(warmup, horizon) for d in operators}
    machine_down = {d: _Window(warmup, horizon) for d in machines}
    transport_busy = _Window(warmup, horizon)
    max_in_use: dict[str, int] = {f"machine:{d}": 0 for d in machines}
    max_in_use.update({f"operator:{d}": 0 for d in operators})
    max_in_use["transporter"] = 0
    capacities = {f"machine:{d}": c for d, c in inputs.machine_capacity.items()}
    capacities.update({f"operator:{d}": c for d, c in inputs.operator_capacity.items()})
    capacities["transporter"] = inputs.transporters

    state = {"arrived": 0, "completed": 0, "wip_units": 0.0}
    wip_area = {"area": 0.0, "last_t": 0.0}
    lead: list[float] = []
    cycle: list[float] = []
    queue_wait: list[float] = []
    dept_wait: dict[str, list[float]] = {d: [] for d in machines}
    transport_wait: list[float] = []
    completed_units = {"units": 0.0}
    dist_loaded = {"m": 0.0, "cost": 0.0}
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
        dist = inputs.distance_m[a, b]
        travel_h = dist / cfg.transporter_speed_m_s / 3600.0
        requested = env.now
        req = transport.request()
        yield req
        max_in_use["transporter"] = max(max_in_use["transporter"], transport.count)
        transport_wait.append(env.now - requested)
        start = env.now
        yield env.timeout(cfg.load_unload_min / MIN_PER_H + travel_h)
        dist_loaded["m"] += dist
        dist_loaded["cost"] += (
            product.batch_size * dist * inputs.move_cost_per_unit_m[product.product_id, a, b]
        )

        def give_back() -> Generator[simpy.Event, None, None]:
            yield env.timeout(travel_h * cfg.empty_return_factor)
            transport_busy.add(start, env.now)
            transport.release(req)

        env.process(give_back())

    def batch_process(
        bid: int,
        product: ProductSpec,
        factors: np.ndarray,
        reworks: np.ndarray,
        arrival: float,
    ) -> Generator[simpy.Event, None, None]:
        tr = BatchTrace(bid, product.product_id, arrival) if trace else None
        first_start: float | None = None
        waited = 0.0
        for idx, step in enumerate(product.steps):
            if idx > 0:
                yield from move(product, product.steps[idx - 1].department_id, step.department_id)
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
            attempts = 1 + int(reworks[idx])
            duration = step.setup_h + step.process_h * float(factors[idx, :attempts].sum())
            yield env.timeout(duration)
            end = env.now
            machine_busy[d].add(m_start, end)
            if oreq is not None:
                operator_busy[d].add(o_start, end)
                operators[d].release(oreq)
            machines[d].release(mreq)
            if tr is not None:
                tr.steps.append((d, o_start, end))
        # completion
        state["completed"] += 1
        wip_change(-float(product.batch_size))
        if tr is not None:
            tr.completion_h = env.now
            traces.append(tr)
        if warmup <= env.now <= horizon:
            lead.append(env.now - arrival)
            cycle.append(env.now - (first_start if first_start is not None else arrival))
            queue_wait.append(waited)
            completed_units["units"] += product.batch_size

    def arrivals(product: ProductSpec) -> Generator[simpy.Event, None, None]:
        rng = stream(seed, f"arrivals:{product.product_id}")
        k = cfg.max_rework_attempts
        cv = cfg.process_time_cv
        n_steps = len(product.steps)
        while True:
            yield env.timeout(float(rng.exponential(1.0 / product.arrival_rate_per_h)))
            if cv > 0:
                factors = rng.gamma(1.0 / cv**2, cv**2, size=(n_steps, k + 1))
            else:
                factors = np.ones((n_steps, k + 1))
            u = rng.random(size=(n_steps, max(k, 1)))
            reworks = np.zeros(n_steps, dtype=int)
            for i, step in enumerate(product.steps):
                n = 0
                while n < k and u[i, n] < step.rework_rate:
                    n += 1
                reworks[i] = n
            state["arrived"] += 1
            wip_change(float(product.batch_size))
            env.process(batch_process(int(state["arrived"]), product, factors, reworks, env.now))

    for p in inputs.products:
        env.process(arrivals(p))
    for f in inputs.failures:
        env.process(failure_process(f))
    env.run(until=horizon)
    wip_change(0.0)  # close the integral at the horizon

    days = window_h / cfg.working_hours_per_day
    metrics: dict[str, float] = {
        "throughput_units_per_day": completed_units["units"] / days,
        "completed_batches_in_window": float(len(lead)),
        "wip_units_mean": wip_area["area"] / window_h,
        "batches_in_system_end": float(state["arrived"] - state["completed"]),
        "loaded_distance_m_per_day": dist_loaded["m"] / (horizon / cfg.working_hours_per_day),
        "handling_cost_per_day": dist_loaded["cost"] / (horizon / cfg.working_hours_per_day),
        "transporter_utilization": transport_busy.total / (window_h * inputs.transporters),
        "transport_wait_h_mean": float(np.mean(transport_wait)) if transport_wait else math.nan,
        "lead_time_h_mean": float(np.mean(lead)) if lead else math.nan,
        "cycle_time_h_mean": float(np.mean(cycle)) if cycle else math.nan,
        "queue_time_h_mean": float(np.mean(queue_wait)) if queue_wait else math.nan,
    }
    for d, w in machine_busy.items():
        metrics[f"machine_utilization_{d}"] = w.total / (window_h * inputs.machine_capacity[d])
        metrics[f"machine_downtime_share_{d}"] = machine_down[d].total / (
            window_h * inputs.machine_capacity[d]
        )
    for d, waits in dept_wait.items():
        metrics[f"queue_wait_h_mean_{d}"] = float(np.mean(waits)) if waits else math.nan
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
