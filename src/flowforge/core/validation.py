"""Cross-table validation of a :class:`FlowForgeDataset` (no geometry; see geometry.constraints)."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable
from enum import StrEnum
from itertools import combinations, pairwise

from pydantic import Field

from flowforge.core.schemas import SCHEMA_VERSION, FFModel, FlowForgeDataset

FLOW_CONSERVATION_REL_TOL = 1e-9


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class ValidationIssue(FFModel):
    code: str
    severity: Severity
    message: str


class ValidationReport(FFModel):
    issues: tuple[ValidationIssue, ...] = Field(default_factory=tuple)

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(i for i in self.issues if i.severity is Severity.ERROR)

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(i for i in self.issues if i.severity is Severity.WARNING)

    @property
    def ok(self) -> bool:
        return not self.errors

    def merged(self, other: ValidationReport) -> ValidationReport:
        return ValidationReport(issues=self.issues + other.issues)


class DatasetValidationError(ValueError):
    def __init__(self, report: ValidationReport) -> None:
        self.report = report
        lines = [f"[{i.code}] {i.message}" for i in report.errors]
        super().__init__("dataset validation failed:\n" + "\n".join(lines))


def _err(code: str, msg: str) -> ValidationIssue:
    return ValidationIssue(code=code, severity=Severity.ERROR, message=msg)


def _warn(code: str, msg: str) -> ValidationIssue:
    return ValidationIssue(code=code, severity=Severity.WARNING, message=msg)


def _duplicates(ids: Iterable[str]) -> list[str]:
    return sorted(k for k, n in Counter(ids).items() if n > 1)


def validate_dataset(ds: FlowForgeDataset) -> ValidationReport:
    """Run all cross-table integrity checks and return a report (never raises)."""
    issues: list[ValidationIssue] = []

    if ds.provenance.schema_version != SCHEMA_VERSION:
        issues.append(
            _err(
                "SCHEMA_VERSION",
                f"dataset schema {ds.provenance.schema_version} != supported {SCHEMA_VERSION}",
            )
        )

    tables: dict[str, list[str]] = {
        "departments": [d.department_id for d in ds.departments],
        "products": [p.product_id for p in ds.products],
        "routing": [r.routing_id for r in ds.routing],
        "flows": [f.flow_id for f in ds.flows],
        "relationships": [r.relation_id for r in ds.relationships],
        "slots": [s.slot_id for s in ds.slots],
        "resources": [r.resource_id for r in ds.resources],
    }
    for table, ids in tables.items():
        for dup in _duplicates(ids):
            issues.append(_err("DUPLICATE_ID", f"{table}: duplicate id {dup}"))

    dept_ids = set(tables["departments"])
    product_ids = set(tables["products"])
    slot_ids = set(tables["slots"])

    issues += _check_references(ds, dept_ids, product_ids, slot_ids)
    issues += _check_routing_and_flows(ds)
    issues += _check_relationships(ds, dept_ids)
    issues += _check_area_budget(ds)
    return ValidationReport(issues=tuple(issues))


def _check_references(
    ds: FlowForgeDataset, dept_ids: set[str], product_ids: set[str], slot_ids: set[str]
) -> list[ValidationIssue]:
    out: list[ValidationIssue] = []

    def missing(kind: str, where: str, ref: str, valid: set[str]) -> None:
        if ref not in valid:
            out.append(_err("UNKNOWN_REFERENCE", f"{where}: unknown {kind} {ref!r}"))

    for r in ds.routing:
        missing("product", f"routing {r.routing_id}", r.product_id, product_ids)
        missing("department", f"routing {r.routing_id}", r.department_id, dept_ids)
    for f in ds.flows:
        missing("product", f"flow {f.flow_id}", f.product_id, product_ids)
        missing("department", f"flow {f.flow_id}", f.from_id, dept_ids)
        missing("department", f"flow {f.flow_id}", f.to_id, dept_ids)
    for rel in ds.relationships:
        missing("department", f"relationship {rel.relation_id}", rel.department_a, dept_ids)
        missing("department", f"relationship {rel.relation_id}", rel.department_b, dept_ids)
    for a in ds.layouts:
        missing("department", f"layout {a.layout_id}", a.department_id, dept_ids)
        missing("slot", f"layout {a.layout_id}", a.slot_id, slot_ids)
    for res in ds.resources:
        if res.department_id is not None:
            missing("department", f"resource {res.resource_id}", res.department_id, dept_ids)
    return out


def _check_routing_and_flows(ds: FlowForgeDataset) -> list[ValidationIssue]:
    """Routing sequences must be contiguous; flows must conserve each product's demand."""
    out: list[ValidationIssue] = []
    steps: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for r in ds.routing:
        steps[r.product_id].append((r.operation_sequence, r.department_id))

    expected_edges: dict[str, list[tuple[str, str]]] = {}
    for pid, items in steps.items():
        items.sort()
        seqs = [s for s, _ in items]
        if seqs != list(range(1, len(seqs) + 1)):
            out.append(_err("ROUTING_SEQUENCE", f"product {pid}: sequence {seqs} not 1..n"))
            continue
        route = [d for _, d in items]
        expected_edges[pid] = list(pairwise(route))

    for p in ds.products:
        if p.product_id not in steps:
            out.append(_err("ROUTING_MISSING", f"product {p.product_id} has no routing"))

    demand = {p.product_id: p.demand_per_day for p in ds.products}
    flows_by_product: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
    for f in ds.flows:
        flows_by_product[f.product_id].append((f.from_id, f.to_id, f.units_per_day))

    for pid, edges in expected_edges.items():
        got = flows_by_product.get(pid, [])
        got_edges = [(a, b) for a, b, _ in got]
        if Counter(got_edges) != Counter(edges):
            out.append(_err("FLOW_ROUTING_MISMATCH", f"product {pid}: flows differ from routing"))
            continue
        for a, b, units in got:
            if pid in demand and not math.isclose(
                units, demand[pid], rel_tol=FLOW_CONSERVATION_REL_TOL
            ):
                out.append(
                    _err(
                        "FLOW_CONSERVATION",
                        f"product {pid} edge {a}->{b}: {units:.6g} units/day != "
                        f"demand {demand[pid]:.6g} units/day",
                    )
                )
    for pid in flows_by_product:
        if pid not in expected_edges and pid in steps:
            continue  # already reported as a routing problem
        if pid not in steps:
            out.append(_err("FLOW_ROUTING_MISMATCH", f"flows reference product {pid} w/o routing"))
    return out


def _check_relationships(ds: FlowForgeDataset, dept_ids: set[str]) -> list[ValidationIssue]:
    out: list[ValidationIssue] = []
    pairs = Counter((r.department_a, r.department_b) for r in ds.relationships)
    for pair, n in pairs.items():
        if n > 1:
            out.append(_err("DUPLICATE_RELATIONSHIP", f"pair {pair} defined {n} times"))
    expected = set(combinations(sorted(dept_ids), 2))
    missing = expected - set(pairs)
    if missing:
        out.append(
            _warn(
                "REL_INCOMPLETE",
                f"{len(missing)} department pair(s) have no relationship (treated as unknown)",
            )
        )
    return out


def _check_area_budget(ds: FlowForgeDataset) -> list[ValidationIssue]:
    total = sum(d.area_m2 for d in ds.departments)
    plant = ds.plant.area_m2
    if total > plant:
        return [_err("AREA_BUDGET", f"departments need {total:.1f} m2 > plant {plant:.1f} m2")]
    return []


def assert_valid(report: ValidationReport) -> None:
    if not report.ok:
        raise DatasetValidationError(report)
