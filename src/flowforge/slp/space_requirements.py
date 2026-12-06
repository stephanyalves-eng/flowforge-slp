"""Department space requirements and assignment-feasibility checks.

Questions answered:
* Do the departments fit in the usable plant area (plant minus corridors and obstacles)?
* Which slots can each department occupy (dimensional fit, fixed departments)?
* Does at least one complete department -> slot assignment exist, honouring hard separations?
* How many exist? (counted exactly by backtracking, up to a cap)

A passing space check is necessary, not sufficient, for a workable layout: circulation, access
and safety allowances are NOT validated here.
"""

from __future__ import annotations

from dataclasses import dataclass

from flowforge.core.schemas import FlowForgeDataset
from flowforge.core.units import GEOM_EPS_M
from flowforge.geometry.layout import layout_slots, slot_gap_m


@dataclass(frozen=True)
class DepartmentSpace:
    department_id: str
    nominal_area_m2: float
    footprint_area_m2: float
    footprint_deviation_ratio: float  # (footprint - nominal) / nominal
    fixed: bool
    compatible_slot_ids: tuple[str, ...]


@dataclass(frozen=True)
class SpaceReport:
    departments: tuple[DepartmentSpace, ...]
    plant_area_m2: float
    blocked_area_m2: float  # corridors + obstacles
    usable_area_m2: float
    required_area_m2: float  # sum of nominal department areas
    slack_area_m2: float  # usable - required
    slot_area_m2: float
    fits_in_usable_area: bool
    assignment_exists: bool
    feasible_assignment_count: int  # exact unless count_truncated
    count_truncated: bool  # True: count stopped at the cap and is a lower bound

    @property
    def utilization(self) -> float:
        return self.required_area_m2 / self.usable_area_m2


def compatible_slots(ds: FlowForgeDataset, baseline_layout_id: str) -> dict[str, tuple[str, ...]]:
    """Slots each department may occupy: dimensional fit; fixed departments keep their slot."""
    baseline = layout_slots(ds, baseline_layout_id)
    out: dict[str, tuple[str, ...]] = {}
    for d in ds.departments:
        if d.fixed:
            out[d.department_id] = (baseline[d.department_id].slot_id,)
            continue
        out[d.department_id] = tuple(
            sorted(
                s.slot_id
                for s in ds.slots
                if d.width_m <= s.width_m + GEOM_EPS_M and d.height_m <= s.height_m + GEOM_EPS_M
            )
        )
    return out


def count_feasible_assignments(
    ds: FlowForgeDataset, baseline_layout_id: str, cap: int = 1_000_000
) -> tuple[int, bool]:
    """Count complete one-to-one assignments honouring fit, fixed slots and hard separations.

    Returns ``(count, truncated)``; ``truncated`` means the cap was reached and ``count`` is a
    lower bound. The search is exact backtracking, most-constrained department first.
    """
    options = compatible_slots(ds, baseline_layout_id)
    slots = {s.slot_id: s for s in ds.slots}
    hard = [
        (r.department_a, r.department_b, r.min_separation_m)
        for r in ds.relationships
        if r.hard_constraint and r.min_separation_m is not None
    ]
    gap: dict[tuple[str, str], float] = {}

    def slot_gap(a: str, b: str) -> float:
        key = (a, b) if a < b else (b, a)
        if key not in gap:
            gap[key] = slot_gap_m(slots[a], slots[b])
        return gap[key]

    order = sorted(options, key=lambda d: (len(options[d]), d))
    placed: dict[str, str] = {}
    used: set[str] = set()
    count = 0

    def ok(dept: str, slot: str) -> bool:
        for a, b, min_sep in hard:
            other = b if dept == a else a if dept == b else None
            if (
                other is not None
                and other in placed
                and slot_gap(slot, placed[other]) + GEOM_EPS_M < min_sep
            ):
                return False
        return True

    def search(k: int) -> bool:
        nonlocal count
        if k == len(order):
            count += 1
            return count >= cap
        dept = order[k]
        for slot in options[dept]:
            if slot in used or not ok(dept, slot):
                continue
            placed[dept] = slot
            used.add(slot)
            stop = search(k + 1)
            used.discard(slot)
            del placed[dept]
            if stop:
                return True
        return False

    truncated = search(0)
    return count, truncated


def analyze_space(
    ds: FlowForgeDataset, baseline_layout_id: str, count_cap: int = 1_000_000
) -> SpaceReport:
    compat = compatible_slots(ds, baseline_layout_id)
    blocked = sum(c.area_m2 for c in ds.plant.corridors) + sum(
        o.area_m2 for o in ds.plant.obstacles
    )
    usable = ds.plant.area_m2 - blocked
    required = sum(d.area_m2 for d in ds.departments)
    depts = tuple(
        DepartmentSpace(
            department_id=d.department_id,
            nominal_area_m2=d.area_m2,
            footprint_area_m2=d.width_m * d.height_m,
            footprint_deviation_ratio=(d.width_m * d.height_m - d.area_m2) / d.area_m2,
            fixed=d.fixed,
            compatible_slot_ids=compat[d.department_id],
        )
        for d in sorted(ds.departments, key=lambda x: x.department_id)
    )
    count, truncated = count_feasible_assignments(ds, baseline_layout_id, count_cap)
    return SpaceReport(
        departments=depts,
        plant_area_m2=ds.plant.area_m2,
        blocked_area_m2=blocked,
        usable_area_m2=usable,
        required_area_m2=required,
        slack_area_m2=usable - required,
        slot_area_m2=sum(s.width_m * s.height_m for s in ds.slots),
        fits_in_usable_area=required <= usable,
        assignment_exists=count > 0,
        feasible_assignment_count=count,
        count_truncated=truncated,
    )
