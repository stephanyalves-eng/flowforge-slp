"""Hypothetical capacity changes for bottleneck studies, derived from the data only.

These helpers return modified COPIES of a dataset; the generated synthetic data is never changed.
Every added resource gets an id with the ``WHATIF-`` prefix so it cannot be mistaken for data, and
results obtained with it must be reported as what-if scenarios.

No utilization target is assumed. The capacity ladder adds one machine at a time to the
department with the highest offered load, and stops at the first configuration in which every
department's offered load is below 1, the mathematical condition for a queue not to grow without
bound. Each step is reported, so the reader sees the whole path.
"""

from __future__ import annotations

from dataclasses import dataclass

from flowforge.core.config import SimulationConfig
from flowforge.core.schemas import FlowForgeDataset, Resource, ResourceType
from flowforge.geometry.routing import RoutingNetwork
from flowforge.simulation.model import SimOptions, build_sim_inputs, offered_load

WHATIF_PREFIX = "WHATIF-"
STABLE_LOAD = 1.0  # offered load must be strictly below this (queue stability condition)


def add_machines(ds: FlowForgeDataset, extra: dict[str, int]) -> FlowForgeDataset:
    """Add ``extra[dept]`` single-capacity machines per department, copying its MTBF/MTTR."""
    new: list[Resource] = []
    for dept, count in sorted(extra.items()):
        if count < 0:
            raise ValueError("extra machines must be non-negative")
        if count == 0:
            continue
        template = next(
            (
                r
                for r in ds.resources
                if r.resource_type is ResourceType.MACHINE and r.department_id == dept
            ),
            None,
        )
        if template is None:
            raise ValueError(f"department {dept} has no machine to copy")
        for k in range(count):
            new.append(
                Resource(
                    resource_id=f"{WHATIF_PREFIX}{dept}-{k + 1}",
                    resource_type=ResourceType.MACHINE,
                    department_id=dept,
                    capacity=1,
                    mtbf_h=template.mtbf_h,
                    mttr_h=template.mttr_h,
                )
            )
    return ds.model_copy(update={"resources": ds.resources + tuple(new)})


@dataclass(frozen=True)
class LadderStep:
    step: int
    added_department: str | None  # None for the as-is starting point
    extra_machines: dict[str, int]  # cumulative
    offered_load: dict[str, float]

    @property
    def max_load(self) -> float:
        return max(self.offered_load.values())

    @property
    def stable(self) -> bool:
        return self.max_load < STABLE_LOAD


def capacity_ladder(
    ds: FlowForgeDataset,
    layout_id: str,
    cfg: SimulationConfig,
    routing: RoutingNetwork | None = None,
    options: SimOptions | None = None,
    max_steps: int = 100,
) -> tuple[LadderStep, ...]:
    """As-is point plus one step per added machine, until every offered load is below 1."""
    extra: dict[str, int] = {}
    steps: list[LadderStep] = []
    added: str | None = None
    for k in range(max_steps + 1):
        inputs = build_sim_inputs(add_machines(ds, extra), layout_id, cfg, routing, options)
        load = offered_load(inputs)
        step = LadderStep(k, added, dict(extra), load)
        steps.append(step)
        if step.stable:
            return tuple(steps)
        added = max(sorted(load), key=lambda d: load[d])  # ties: smallest department id
        extra[added] = extra.get(added, 0) + 1
    raise RuntimeError("capacity ladder did not become stable")
