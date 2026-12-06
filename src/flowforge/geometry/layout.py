"""Read-only layout helpers: which slot holds which department, gaps and centroid distances."""

from __future__ import annotations

from flowforge.core.schemas import FlowForgeDataset, Slot
from flowforge.geometry.constraints import rect_polygon

# Label attached to every number computed from centroid distances (see docs/methodology.md).
DISTANCE_METHOD_MANHATTAN_CENTROID = "APPROXIMATE_MANHATTAN_CENTROID"


def layout_slots(ds: FlowForgeDataset, layout_id: str) -> dict[str, Slot]:
    """Map department_id -> Slot for one layout. Raises ValueError if the layout is unknown."""
    slots = {s.slot_id: s for s in ds.slots}
    out = {a.department_id: slots[a.slot_id] for a in ds.layouts if a.layout_id == layout_id}
    if not out:
        raise ValueError(f"layout {layout_id!r} has no assignments")
    return out


def slot_gap_m(a: Slot, b: Slot) -> float:
    """Shortest straight-line distance between two slot rectangles (0 when touching)."""
    return float(rect_polygon(a.rect).distance(rect_polygon(b.rect)))


def slot_centroid_m(s: Slot) -> tuple[float, float]:
    return (s.x_m + s.width_m / 2, s.y_m + s.height_m / 2)


def manhattan_centroid_distance_m(a: Slot, b: Slot) -> float:
    """Manhattan distance between slot centroids.

    An explicitly labelled APPROXIMATION of transport distance: it ignores the corridor network
    and blocked routes. Routed distances arrive in Phase 3.
    """
    (ax, ay), (bx, by) = slot_centroid_m(a), slot_centroid_m(b)
    return abs(ax - bx) + abs(ay - by)
