"""Routed transport distances over the corridor network.

Model
-----
* Circulation space is the union of the plant's axis-aligned corridor rectangles.
* Forklifts travel rectilinearly: inside one corridor rectangle the distance between two points
  is their Manhattan distance (the rectangle is convex, so an L-shaped path stays inside).
* Every slot has an access point. It must lie in a corridor; otherwise the slot is unreachable.
* Where corridors intersect, travel can change corridor at the corners or the centre of the
  intersection rectangle ("portals"). With a single corridor the result is exact; with several
  it is an upper bound (never shorter than the true shortest path).
* An L-shaped leg that crosses an obstacle is dropped (both L orientations are tried). The
  router does not search for detours inside a corridor, so it may report a slot pair as
  unreachable when a detour exists. That is the conservative direction.
* Unreachable pairs have distance ``math.inf``. They are infeasible, never zero.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from itertools import combinations

import networkx as nx
import numpy as np
from numpy.typing import NDArray
from shapely.geometry import LineString

from flowforge.core.schemas import Corridor, PlantSpec, Slot
from flowforge.core.units import GEOM_EPS_M
from flowforge.geometry.constraints import rect_polygon

DISTANCE_METHOD_ROUTED = "ROUTED_CORRIDOR_MANHATTAN"

Point = tuple[float, float]


def _in_rect(p: Point, c: Corridor) -> bool:
    eps = GEOM_EPS_M
    return c.x_m - eps <= p[0] <= c.x2_m + eps and c.y_m - eps <= p[1] <= c.y2_m + eps


def _intersection_portals(a: Corridor, b: Corridor) -> list[Point]:
    x1, x2 = max(a.x_m, b.x_m), min(a.x2_m, b.x2_m)
    y1, y2 = max(a.y_m, b.y_m), min(a.y2_m, b.y2_m)
    if x1 > x2 + GEOM_EPS_M or y1 > y2 + GEOM_EPS_M:
        return []
    pts = {(x1, y1), (x1, y2), (x2, y1), (x2, y2), ((x1 + x2) / 2, (y1 + y2) / 2)}
    return sorted(pts)


class RoutingNetwork:
    """All-pairs routed distances between slot access points."""

    def __init__(self, plant: PlantSpec, slots: Iterable[Slot]) -> None:
        self._slot_ids: tuple[str, ...] = tuple(s.slot_id for s in slots)
        slot_list = list(slots)
        self._graph: nx.Graph = nx.Graph()
        obstacles = [rect_polygon(o) for o in plant.obstacles]
        corridors = list(plant.corridors)

        access: dict[str, Point] = {s.slot_id: (s.access_x_m, s.access_y_m) for s in slot_list}
        members: list[list[str]] = [[] for _ in corridors]  # node names per corridor
        coords: dict[str, Point] = {}

        for sid, pt in access.items():
            name = f"slot:{sid}"
            coords[name] = pt
            self._graph.add_node(name)
            for ci, c in enumerate(corridors):
                if _in_rect(pt, c):
                    members[ci].append(name)

        for (ai, a), (bi, b) in combinations(enumerate(corridors), 2):
            for k, pt in enumerate(_intersection_portals(a, b)):
                name = f"portal:{a.corridor_id}|{b.corridor_id}|{k}"
                coords[name] = pt
                self._graph.add_node(name)
                members[ai].append(name)
                members[bi].append(name)

        for names in members:
            for u, v in combinations(sorted(set(names)), 2):
                w = self._leg_length(coords[u], coords[v], obstacles)
                if w is not None and (
                    not self._graph.has_edge(u, v) or w < self._graph[u][v]["weight"]
                ):
                    self._graph.add_edge(u, v, weight=w)

        self._dist: dict[str, dict[str, float]] = {}
        for sid in self._slot_ids:
            lengths = nx.single_source_dijkstra_path_length(self._graph, f"slot:{sid}")
            self._dist[sid] = {
                other: float(lengths[f"slot:{other}"])
                for other in self._slot_ids
                if f"slot:{other}" in lengths
            }

    @staticmethod
    def _leg_length(a: Point, b: Point, obstacles: list[object]) -> float | None:
        length = abs(a[0] - b[0]) + abs(a[1] - b[1])
        if not obstacles:
            return length
        for corner in ((a[0], b[1]), (b[0], a[1])):
            path = LineString([a, corner, b])
            if all(path.intersection(o).length <= GEOM_EPS_M for o in obstacles):
                return length
        return None

    @property
    def slot_ids(self) -> tuple[str, ...]:
        return self._slot_ids

    def distance_m(self, slot_a: str, slot_b: str) -> float:
        """Routed distance in metres; 0 for the same slot; ``inf`` if unreachable."""
        if slot_a == slot_b:
            return 0.0
        return self._dist[slot_a].get(slot_b, math.inf)

    def matrix(self, slot_ids: Iterable[str] | None = None) -> NDArray[np.float64]:
        ids = tuple(slot_ids) if slot_ids is not None else self._slot_ids
        m = np.zeros((len(ids), len(ids)))
        for i, a in enumerate(ids):
            for j, b in enumerate(ids):
                m[i, j] = self.distance_m(a, b)
        return m

    def unreachable_slots(self) -> tuple[str, ...]:
        """Slots that cannot reach every other slot."""
        return tuple(
            sid
            for sid in self._slot_ids
            if any(math.isinf(self.distance_m(sid, o)) for o in self._slot_ids if o != sid)
        )
