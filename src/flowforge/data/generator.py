"""Reproducible synthetic dataset generator for the FF-SLP-001 case.

The same ``PlantConfig`` (including ``random_seed``) always yields an identical dataset.
Each table draws from its own child stream of ``numpy.random.SeedSequence`` so adding a
table never perturbs the numbers of the others.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np

import flowforge
from flowforge.core.config import PlantConfig
from flowforge.core.provenance import config_hash
from flowforge.core.schemas import (
    SCHEMA_VERSION,
    Closeness,
    Flow,
    FlowForgeDataset,
    LayoutAssignment,
    Product,
    Provenance,
    Relationship,
    Resource,
    ResourceType,
    RoutingStep,
    Slot,
)
from flowforge.core.units import FIELD_UNITS

GENERATOR_NAME = "flowforge.data.generator"
BASELINE_LAYOUT_ID = "L-S0"
BASELINE_SCENARIO_ID = "S0"

ASSUMPTIONS: tuple[str, ...] = (
    "All values are synthetic assumptions; none is a measurement of a real plant.",
    "Departments are axis-aligned rectangles, 19 m deep, without rotation.",
    "Slots are derived from the baseline arrangement; baseline is illustrative, not optimized.",
    "Flows are derived from routing; each product's demand is conserved on every edge.",
    "Scrap is zero; rework_rate is recorded per operation but generates no extra flow yet.",
    "Qualitative REL entries are unreviewed placeholders awaiting human review.",
    "The 160 m2 not allocated to departments is NOT a validated circulation/safety allowance.",
)

_STREAMS = ("products", "routing", "flows", "resources")


def _uniform(rng: np.random.Generator, rng_range: tuple[float, float]) -> float:
    lo, hi = rng_range
    return float(lo) if lo == hi else float(rng.uniform(lo, hi))


def _product_streams(seed: int) -> dict[str, np.random.Generator]:
    children = np.random.SeedSequence(seed).spawn(len(_STREAMS))
    return {name: np.random.default_rng(c) for name, c in zip(_STREAMS, children, strict=True)}


def generate_dataset(cfg: PlantConfig) -> FlowForgeDataset:
    """Build the full synthetic dataset from a validated configuration."""
    rng = _product_streams(cfg.random_seed)

    # ---- products, routing, flows
    products: list[Product] = []
    routing: list[RoutingStep] = []
    flows: list[Flow] = []
    flow_n = 0
    for fam in cfg.families:
        for ps in fam.products:
            demand = float(round(_uniform(rng["products"], fam.demand_per_day_range)))
            products.append(
                Product(
                    product_id=ps.product_id,
                    name=ps.name,
                    family=fam.family_id,
                    demand_per_day=demand,
                    batch_size_units=fam.batch_size_units,
                )
            )
            for seq, dept in enumerate(ps.route, start=1):
                op = cfg.operations[dept]
                routing.append(
                    RoutingStep(
                        routing_id=f"R-{ps.product_id}-{seq:02d}",
                        product_id=ps.product_id,
                        operation_sequence=seq,
                        department_id=dept,
                        process_time_min_per_unit=round(
                            _uniform(rng["routing"], op.process_time_min_per_unit), 3
                        ),
                        setup_time_min_per_batch=round(
                            _uniform(rng["routing"], op.setup_time_min_per_batch), 3
                        ),
                        rework_rate=round(_uniform(rng["routing"], op.rework_rate), 4),
                    )
                )
            unit_cost = round(_uniform(rng["flows"], fam.handling_cost_per_unit_m_range), 5)
            for a, b in zip(ps.route, ps.route[1:], strict=False):
                flow_n += 1
                flows.append(
                    Flow(
                        flow_id=f"FL{flow_n:03d}",
                        product_id=ps.product_id,
                        from_id=a,
                        to_id=b,
                        trips_per_day=demand / fam.units_per_trip,
                        units_per_trip=fam.units_per_trip,
                        handling_cost_per_unit_m=unit_cost,
                    )
                )

    # ---- slots + baseline layout from the band arrangement
    dept_by_id = {d.department_id: d for d in cfg.departments}
    slots: list[Slot] = []
    layout: list[LayoutAssignment] = []
    n = 0
    for band in cfg.bands:
        x = band.x_start_m
        # left-to-right items: (department_id, or None for a spare slot, slot width in m)
        items: list[tuple[str | None, float]] = []
        order = band.department_order
        for idx in range(len(order) + 1):
            items += [(None, sp.width_m) for sp in band.spare_slots if sp.before_index == idx]
            if idx < len(order):
                items.append((order[idx], dept_by_id[order[idx]].width_m))
        for dept_id, width in items:
            n += 1
            slot_id = f"SL{n:02d}"
            slots.append(
                Slot(
                    slot_id=slot_id,
                    x_m=x,
                    y_m=band.y_m,
                    width_m=width,
                    height_m=band.height_m,
                    access_x_m=x + width / 2,
                    access_y_m=band.access_y_m,
                )
            )
            if dept_id is not None:  # spare slots stay empty in the baseline
                layout.append(
                    LayoutAssignment(
                        layout_id=BASELINE_LAYOUT_ID,
                        scenario_id=BASELINE_SCENARIO_ID,
                        department_id=dept_id,
                        slot_id=slot_id,
                    )
                )
            x += width

    # ---- relationships: complete REL chart; unlisted pairs are U / NO_RELATION
    listed = {tuple(sorted((r.a, r.b))): r for r in cfg.relationships}
    relationships: list[Relationship] = []
    for a, b in combinations(sorted(dept_by_id), 2):
        spec = listed.get((a, b))
        if spec is None:
            relationships.append(
                Relationship(
                    relation_id=f"REL-{a}-{b}",
                    department_a=a,
                    department_b=b,
                    closeness=Closeness.U,
                    reason_code="NO_RELATION",
                    reason="No stated relationship",
                )
            )
        else:
            relationships.append(
                Relationship(
                    relation_id=f"REL-{a}-{b}",
                    department_a=a,
                    department_b=b,
                    closeness=spec.closeness,
                    reason_code=spec.reason_code,
                    reason=spec.reason,
                    hard_constraint=spec.hard_constraint,
                    min_separation_m=spec.min_separation_m,
                )
            )

    # ---- resources
    resources: list[Resource] = []
    r_n = 0
    for dept_id in sorted(dept_by_id):
        for _ in range(cfg.resources.machines_per_department.get(dept_id, 0)):
            r_n += 1
            resources.append(
                Resource(
                    resource_id=f"RES-{r_n:03d}",
                    resource_type=ResourceType.MACHINE,
                    department_id=dept_id,
                    capacity=1,
                    mtbf_h=round(_uniform(rng["resources"], cfg.resources.mtbf_h_range), 1),
                    mttr_h=round(_uniform(rng["resources"], cfg.resources.mttr_h_range), 2),
                )
            )
        ops = cfg.resources.operators_per_department.get(dept_id, 0)
        if ops:
            r_n += 1
            resources.append(
                Resource(
                    resource_id=f"RES-{r_n:03d}",
                    resource_type=ResourceType.OPERATOR,
                    department_id=dept_id,
                    capacity=ops,
                )
            )
    for _ in range(cfg.resources.transporters):  # one resource per vehicle (schema 1.2.0)
        r_n += 1
        mtbf = cfg.resources.transporter_mtbf_h_range
        mttr = cfg.resources.transporter_mttr_h_range
        resources.append(
            Resource(
                resource_id=f"RES-{r_n:03d}",
                resource_type=ResourceType.TRANSPORTER,
                capacity=1,
                mtbf_h=round(_uniform(rng["resources"], mtbf), 1) if mtbf else None,
                mttr_h=round(_uniform(rng["resources"], mttr), 2) if mttr else None,
                speed_m_s=cfg.resources.transporter_speed_m_s,
                load_unload_min=cfg.resources.transporter_load_unload_min,
            )
        )

    provenance = Provenance(
        dataset_id=cfg.dataset_id,
        schema_version=SCHEMA_VERSION,
        random_seed=cfg.random_seed,
        generated_at=cfg.generated_at,
        generator=GENERATOR_NAME,
        generator_version=flowforge.__version__,
        config_hash=config_hash(cfg.model_dump(mode="json")),
        currency=cfg.currency,
        assumptions=ASSUMPTIONS,
        units=dict(FIELD_UNITS),
    )
    return FlowForgeDataset(
        provenance=provenance,
        plant=cfg.plant,
        departments=cfg.departments,
        products=tuple(products),
        routing=tuple(routing),
        flows=tuple(flows),
        relationships=tuple(relationships),
        slots=tuple(slots),
        layouts=tuple(layout),
        resources=tuple(resources),
    )
