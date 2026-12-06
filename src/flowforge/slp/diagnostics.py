"""SLP diagnostics for one layout: material flow, proximity conflicts, space and review items.

Every distance-based number carries ``distance_method``. The default is a Manhattan distance
between slot centroids, an APPROXIMATION that ignores the corridor network. These figures
describe the *synthetic* input data under that approximation; they are not measurements and
not simulation or optimization results.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from flowforge.core.config import SlpConfig
from flowforge.core.schemas import Closeness, FlowForgeDataset, Relationship
from flowforge.core.units import GEOM_EPS_M
from flowforge.geometry.layout import (
    DISTANCE_METHOD_MANHATTAN_CENTROID,
    layout_slots,
    manhattan_centroid_distance_m,
    slot_gap_m,
)
from flowforge.slp.from_to import FromToMatrix
from flowforge.slp.relationships import RelationshipDiscrepancy
from flowforge.slp.space_requirements import SpaceReport


class FindingLevel(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


@dataclass(frozen=True)
class Finding:
    code: str
    level: FindingLevel
    message: str


@dataclass(frozen=True)
class PairCost:
    from_id: str
    to_id: str
    units_per_day: float
    distance_m: float
    cost_per_day: float  # currency/day = handling_cost_per_m_day * distance_m


@dataclass(frozen=True)
class DiagnosticReport:
    layout_id: str
    distance_method: str
    approx_handling_cost_per_day: float
    pair_costs: tuple[PairCost, ...]  # largest cost first
    findings: tuple[Finding, ...]

    @property
    def has_errors(self) -> bool:
        return any(f.level is FindingLevel.ERROR for f in self.findings)

    def to_markdown(self, top_n: int = 10) -> str:
        lines = [
            f"# SLP diagnostics: layout {self.layout_id}",
            "",
            f"Distance method: `{self.distance_method}` (approximation; not routed distance).",
            f"Approximate handling cost: {self.approx_handling_cost_per_day:.2f} currency/day "
            "(synthetic data, not a measurement).",
            "",
            f"## Highest-cost flows (top {top_n})",
            "",
            "| From | To | Units/day | Distance (m) | Cost/day |",
            "|---|---|---:|---:|---:|",
        ]
        for p in self.pair_costs[:top_n]:
            lines.append(
                f"| {p.from_id} | {p.to_id} | {p.units_per_day:.1f} | "
                f"{p.distance_m:.1f} | {p.cost_per_day:.2f} |"
            )
        lines += ["", "## Findings", ""]
        if not self.findings:
            lines.append("None.")
        for f in self.findings:
            lines.append(f"- **{f.level.value.upper()}** `{f.code}`: {f.message}")
        return "\n".join(lines) + "\n"


def _max_gap(c: Closeness, cfg: SlpConfig) -> float | None:
    return {
        Closeness.A: cfg.proximity.max_gap_a_m,
        Closeness.E: cfg.proximity.max_gap_e_m,
        Closeness.I: cfg.proximity.max_gap_i_m,
    }.get(c)


def diagnose_layout(
    ds: FlowForgeDataset,
    layout_id: str,
    ft: FromToMatrix,
    qualitative: Iterable[Relationship],
    flow_derived: Iterable[Relationship],
    cfg: SlpConfig,
    discrepancies: Iterable[RelationshipDiscrepancy] = (),
    space: SpaceReport | None = None,
) -> DiagnosticReport:
    slots = layout_slots(ds, layout_id)
    findings: list[Finding] = []

    # ---- material-flow cost under the approximate distance
    costs: list[PairCost] = []
    for i, a in enumerate(ft.department_ids):
        for j, b in enumerate(ft.department_ids):
            units = float(ft.units_per_day[i, j])
            if units <= 0:
                continue
            dist = manhattan_centroid_distance_m(slots[a], slots[b])
            costs.append(
                PairCost(a, b, units, dist, float(ft.handling_cost_per_m_day[i, j]) * dist)
            )
    costs.sort(key=lambda p: (-p.cost_per_day, p.from_id, p.to_id))

    # ---- proximity conflicts
    flagged: set[tuple[str, str]] = set()
    for r in sorted(qualitative, key=lambda x: (x.department_a, x.department_b)):
        key = (r.department_a, r.department_b)
        gap = slot_gap_m(slots[key[0]], slots[key[1]])
        if r.hard_constraint and r.min_separation_m is not None:
            if gap + GEOM_EPS_M < r.min_separation_m:
                findings.append(
                    Finding(
                        "HARD_SEPARATION_VIOLATED",
                        FindingLevel.ERROR,
                        f"{key[0]}/{key[1]} gap {gap:.1f} m < required "
                        f"{r.min_separation_m:.1f} m ({r.reason_code})",
                    )
                )
        elif r.closeness is Closeness.X and gap + GEOM_EPS_M < cfg.proximity.min_gap_x_m:
            findings.append(
                Finding(
                    "X_TOO_CLOSE",
                    FindingLevel.WARNING,
                    f"{key[0]}/{key[1]} marked X but gap is {gap:.1f} m "
                    f"(< {cfg.proximity.min_gap_x_m:.1f} m)",
                )
            )
        limit = _max_gap(r.closeness, cfg)
        if limit is not None and gap > limit + GEOM_EPS_M:
            flagged.add(key)
            findings.append(
                Finding(
                    "REL_TOO_FAR",
                    FindingLevel.WARNING,
                    f"{key[0]}/{key[1]} rated {r.closeness.value} but gap is {gap:.1f} m "
                    f"(> {limit:.1f} m)",
                )
            )
    for r in sorted(flow_derived, key=lambda x: (x.department_a, x.department_b)):
        key = (r.department_a, r.department_b)
        limit = _max_gap(r.closeness, cfg)
        if limit is None or key in flagged:
            continue
        gap = slot_gap_m(slots[key[0]], slots[key[1]])
        if gap > limit + GEOM_EPS_M:
            findings.append(
                Finding(
                    "FLOW_TOO_FAR",
                    FindingLevel.WARNING,
                    f"{key[0]}/{key[1]} flow-derived {r.closeness.value} but gap is "
                    f"{gap:.1f} m (> {limit:.1f} m)",
                )
            )

    # ---- review items
    for d in discrepancies:
        findings.append(
            Finding(
                "REL_FLOW_DISCREPANCY",
                FindingLevel.INFO,
                f"{d.department_a}/{d.department_b}: judgment {d.qualitative.value} vs "
                f"flow-derived {d.flow_derived.value} ({d.flow_units_per_day:.1f} units/day, "
                f"{d.kind.value}); needs human review",
            )
        )

    # ---- space
    if space is not None:
        if not space.fits_in_usable_area:
            findings.append(
                Finding(
                    "SPACE_OVER_CAPACITY",
                    FindingLevel.ERROR,
                    f"departments need {space.required_area_m2:.0f} m2 but only "
                    f"{space.usable_area_m2:.0f} m2 is usable",
                )
            )
        if not space.assignment_exists:
            findings.append(
                Finding(
                    "NO_FEASIBLE_ASSIGNMENT",
                    FindingLevel.ERROR,
                    "no complete department-to-slot assignment satisfies fit, fixed and "
                    "hard-separation constraints",
                )
            )
        else:
            suffix = "+ (count truncated)" if space.count_truncated else ""
            level = (
                FindingLevel.WARNING if space.feasible_assignment_count == 1 else FindingLevel.INFO
            )
            findings.append(
                Finding(
                    "ASSIGNMENT_FREEDOM",
                    level,
                    f"{space.feasible_assignment_count}{suffix} feasible assignments; "
                    f"utilization {space.utilization:.1%} of usable area; "
                    "circulation not validated",
                )
            )

    return DiagnosticReport(
        layout_id=layout_id,
        distance_method=DISTANCE_METHOD_MANHATTAN_CENTROID,
        approx_handling_cost_per_day=sum(p.cost_per_day for p in costs),
        pair_costs=tuple(costs),
        findings=tuple(findings),
    )
