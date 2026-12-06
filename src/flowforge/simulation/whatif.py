"""Hypothetical capacity changes for bottleneck studies.

These helpers return modified COPIES of a dataset; the generated synthetic data is never
changed. Every added resource gets an id with the ``WHATIF-`` prefix so it cannot be mistaken for
data, and results obtained with it must be reported as what-if scenarios.
"""

from __future__ import annotations

import math

from flowforge.core.config import SimulationConfig
from flowforge.core.schemas import FlowForgeDataset, Resource, ResourceType
from flowforge.simulation.model import SimInputs, offered_load

WHATIF_PREFIX = "WHATIF-"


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


def required_extra_machines(
    inputs: SimInputs, cfg: SimulationConfig, target_utilization: float
) -> dict[str, int]:
    """Smallest number of added single machines per department so that offered load <=
    ``target_utilization``. Offered load is expected demand over available capacity."""
    if not 0 < target_utilization < 1:
        raise ValueError("target_utilization must be in (0, 1)")
    load = offered_load(inputs, cfg)
    down: dict[str, float] = {}
    for f in inputs.failures:
        down[f.department_id] = down.get(f.department_id, 0.0) + f.capacity * (
            f.mttr_h / (f.mtbf_h + f.mttr_h)
        )
    extra: dict[str, int] = {}
    for d, rho in load.items():
        if rho <= target_utilization:
            continue
        cap = inputs.machine_capacity[d] - down.get(d, 0.0)
        work = rho * cap  # machine-equivalents of work per hour
        # each added machine contributes its availability (same MTBF/MTTR as the template)
        avail = 1.0 - _unavail(inputs, d)
        need = math.ceil((work / target_utilization - cap) / avail - 1e-12)
        extra[d] = max(need, 1)
    return extra


def _unavail(inputs: SimInputs, dept: str) -> float:
    fs = [f for f in inputs.failures if f.department_id == dept]
    if not fs:
        return 0.0
    f = fs[0]
    return f.mttr_h / (f.mtbf_h + f.mttr_h)
