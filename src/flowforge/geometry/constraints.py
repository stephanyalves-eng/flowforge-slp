"""Geometric validation of slots and layouts (Shapely).

Modelling assumptions (documented in docs/methodology.md):
* Departments occupy axis-aligned rectangles placed *inside* a slot; no rotation in the MVP.
* Touching boundaries are allowed; overlap means positive intersection area.
* Hard-separation checks use slot-to-slot distance, which is a lower bound of the true
  department-to-department distance (departments lie inside their slots), so a pass is
  conservative.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from shapely.geometry import Point, Polygon, box

from flowforge.core.schemas import (
    Department,
    FlowForgeDataset,
    PlantSpec,
    Rect,
    Slot,
)
from flowforge.core.units import GEOM_EPS_M
from flowforge.core.validation import Severity, ValidationIssue, ValidationReport

_AREA_EPS_M2 = 1e-9


def _err(code: str, msg: str) -> ValidationIssue:
    return ValidationIssue(code=code, severity=Severity.ERROR, message=msg)


def rect_polygon(r: Rect) -> Polygon:
    return box(r.x_m, r.y_m, r.x2_m, r.y2_m)


def check_slots(plant: PlantSpec, slots: tuple[Slot, ...]) -> list[ValidationIssue]:
    """Slots lie inside the plant, avoid obstacles/corridors, never overlap, and are reachable."""
    out: list[ValidationIssue] = []
    plant_poly = box(0, 0, plant.width_m, plant.height_m)
    blocked = [(f"corridor {c.corridor_id}", rect_polygon(c)) for c in plant.corridors]
    blocked += [(f"obstacle {o.obstacle_id}", rect_polygon(o)) for o in plant.obstacles]
    corridor_polys = [rect_polygon(c) for c in plant.corridors]

    polys = {s.slot_id: rect_polygon(s.rect) for s in slots}
    for s in slots:
        poly = polys[s.slot_id]
        if not plant_poly.buffer(GEOM_EPS_M).contains(poly):
            out.append(_err("SLOT_OUTSIDE_PLANT", f"{s.slot_id} extends outside the plant"))
        for label, bpoly in blocked:
            if poly.intersection(bpoly).area > _AREA_EPS_M2:
                out.append(_err("SLOT_BLOCKED", f"{s.slot_id} overlaps {label}"))
        access = Point(s.access_x_m, s.access_y_m)
        if not any(cp.distance(access) <= GEOM_EPS_M for cp in corridor_polys):
            out.append(_err("SLOT_ACCESS", f"{s.slot_id} access point is not on a corridor"))

    ids = [s.slot_id for s in slots]
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            if polys[a].intersection(polys[b]).area > _AREA_EPS_M2:
                out.append(_err("SLOT_OVERLAP", f"slots {a} and {b} overlap"))
    return out


def _fits(dept: Department, slot: Slot) -> bool:
    return dept.width_m <= slot.width_m + GEOM_EPS_M and dept.height_m <= slot.height_m + GEOM_EPS_M


def check_layout(
    ds: FlowForgeDataset, layout_id: str, baseline_layout_id: str | None = None
) -> list[ValidationIssue]:
    """Feasibility of one layout: completeness, uniqueness, fit, fixed depts, hard separation."""
    out: list[ValidationIssue] = []
    rows = [a for a in ds.layouts if a.layout_id == layout_id]
    if not rows:
        return [_err("LAYOUT_MISSING", f"layout {layout_id} has no assignments")]

    depts = {d.department_id: d for d in ds.departments}
    slots = {s.slot_id: s for s in ds.slots}
    by_dept = Counter(a.department_id for a in rows)
    by_slot = Counter(a.slot_id for a in rows)

    for dept_id in depts:
        n_placed = by_dept.get(dept_id, 0)
        if n_placed != 1:
            out.append(_err("LAYOUT_DEPT_COUNT", f"{layout_id}: {dept_id} placed {n_placed}x"))
    for s, n in by_slot.items():
        if n > 1:
            out.append(_err("LAYOUT_SLOT_SHARED", f"{layout_id}: slot {s} holds {n} departments"))

    for a in rows:
        dept, slot = depts.get(a.department_id), slots.get(a.slot_id)
        if dept is not None and slot is not None and not _fits(dept, slot):
            out.append(_err("LAYOUT_DOES_NOT_FIT", f"{layout_id}: {dept.department_id} > slot"))

    if baseline_layout_id is not None and baseline_layout_id != layout_id:
        base = {a.department_id: a.slot_id for a in ds.layouts if a.layout_id == baseline_layout_id}
        placed = {a.department_id: a.slot_id for a in rows}
        for d in depts.values():
            if d.fixed and placed.get(d.department_id) != base.get(d.department_id):
                out.append(
                    _err("LAYOUT_FIXED_MOVED", f"{layout_id}: fixed {d.department_id} moved")
                )

    placed_slot = {a.department_id: a.slot_id for a in rows}
    for rel in ds.relationships:
        if not rel.hard_constraint or rel.min_separation_m is None:
            continue
        sa, sb = placed_slot.get(rel.department_a), placed_slot.get(rel.department_b)
        if sa in slots and sb in slots:
            gap = rect_polygon(slots[sa].rect).distance(rect_polygon(slots[sb].rect))
            if gap + GEOM_EPS_M < rel.min_separation_m:
                out.append(
                    _err(
                        "LAYOUT_HARD_SEPARATION",
                        f"{layout_id}: {rel.department_a}/{rel.department_b} gap {gap:.2f} m "
                        f"< required {rel.min_separation_m:.2f} m ({rel.reason_code})",
                    )
                )
    return out


def validate_geometry(
    ds: FlowForgeDataset, baseline_layout_id: str | None = None
) -> ValidationReport:
    """Validate slots plus every layout present in the dataset."""
    issues = check_slots(ds.plant, ds.slots)
    layout_ids: dict[str, int] = defaultdict(int)
    for a in ds.layouts:
        layout_ids[a.layout_id] += 1
    for lid in sorted(layout_ids):
        issues += check_layout(ds, lid, baseline_layout_id)
    return ValidationReport(issues=tuple(issues))
