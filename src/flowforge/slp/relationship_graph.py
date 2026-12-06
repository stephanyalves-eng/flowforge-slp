"""Weighted relationship diagram as a NetworkX graph.

IMPORTANT: this graph is a *relationship diagram*, not a geometric layout. Nodes have no
coordinates and a "good" graph says nothing about whether the departments can be placed
without overlap. Feasible placement is the job of the geometry/optimization modules.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import networkx as nx

from flowforge.core.schemas import Closeness, Department, Relationship
from flowforge.slp.from_to import FromToMatrix


def build_relationship_graph(
    departments: Iterable[Department],
    relationships: Iterable[Relationship],
    weights: Mapping[Closeness, float],
    ft: FromToMatrix | None = None,
) -> nx.Graph:
    """Undirected graph: node = department, edge = qualitative REL entry (+ optional flow).

    Edge attributes: ``closeness`` (str), ``rel_weight`` (float), ``reason_code``, ``hard``
    (bool), ``min_separation_m`` and, when ``ft`` is given, ``flow_units_per_day`` (symmetric,
    units/day). Pairs with U and no flow are kept so the graph is complete over listed pairs.
    """
    g: nx.Graph = nx.Graph(kind="relationship_diagram", geometric=False)
    for d in sorted(departments, key=lambda x: x.department_id):
        g.add_node(d.department_id, name=d.name, area_m2=d.area_m2, fixed=d.fixed)
    sym = ft.symmetric_units_per_day() if ft is not None else None
    for r in relationships:
        if r.department_a not in g or r.department_b not in g:
            raise ValueError(f"relationship {r.relation_id} references an unknown department")
        attrs: dict[str, object] = {
            "closeness": r.closeness.value,
            "rel_weight": float(weights[r.closeness]),
            "reason_code": r.reason_code,
            "hard": r.hard_constraint,
            "min_separation_m": r.min_separation_m,
        }
        if ft is not None and sym is not None:
            attrs["flow_units_per_day"] = float(
                sym[ft.index(r.department_a), ft.index(r.department_b)]
            )
        g.add_edge(r.department_a, r.department_b, **attrs)
    return g


def strongest_edges(g: nx.Graph, n: int = 5) -> list[tuple[str, str, float]]:
    """The ``n`` edges with the highest REL weight (ties broken by node ids)."""
    edges = [(a, b, float(data["rel_weight"])) for a, b, data in g.edges(data=True)]
    edges.sort(key=lambda e: (-e[2], e[0], e[1]))
    return edges[:n]
