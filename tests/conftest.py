from __future__ import annotations

from pathlib import Path

import pytest

from flowforge.core.config import PlantConfig, SlpConfig, load_plant_config, load_slp_config
from flowforge.core.schemas import FlowForgeDataset
from flowforge.data.generator import generate_dataset

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def plant_config() -> PlantConfig:
    return load_plant_config(ROOT / "configs" / "plant.yaml")


@pytest.fixture(scope="session")
def dataset(plant_config: PlantConfig) -> FlowForgeDataset:
    return generate_dataset(plant_config)


@pytest.fixture()
def tiny_dataset() -> FlowForgeDataset:
    """Hand-built 3-department dataset used for hand-calculated reference tests.

    Slots (m):  SL01 (0,0,10x9)  SL02 (10,0,10x9)  SL03 (0,11,10x9); corridor y in [9, 11].
    P1 (100 u/d): D01 -> D02 -> D03, 10 u/trip, cost 0.50 per unit*m
    P2 ( 40 u/d): D01 -> D03,        20 u/trip, cost 0.25 per unit*m
    """
    from flowforge.core.schemas import (
        Closeness,
        Corridor,
        Department,
        Flow,
        LayoutAssignment,
        PlantSpec,
        Product,
        Provenance,
        Relationship,
        RoutingStep,
        Slot,
    )

    def dept(i: int) -> Department:
        return Department(
            department_id=f"D0{i}", name=f"Dept {i}", area_m2=90, width_m=10, height_m=9
        )

    def route(rid: str, pid: str, seq: int, dep: str) -> RoutingStep:
        return RoutingStep(
            routing_id=rid,
            product_id=pid,
            operation_sequence=seq,
            department_id=dep,
            process_time_min_per_unit=1.0,
            setup_time_min_per_batch=0.0,
        )

    def rel(a: str, b: str, c: Closeness, code: str) -> Relationship:
        return Relationship(
            relation_id=f"REL-{a}-{b}",
            department_a=a,
            department_b=b,
            closeness=c,
            reason_code=code,
            reason="test",
        )

    return FlowForgeDataset(
        provenance=Provenance(
            dataset_id="TINY",
            random_seed=0,
            generated_at="2026-01-01T00:00:00Z",
            generator="tests",
            generator_version="0",
            config_hash="0" * 64,
            currency="USD",
        ),
        plant=PlantSpec(
            plant_id="PT",
            name="tiny",
            width_m=30,
            height_m=20,
            shifts_per_day=1,
            shift_duration_h=8,
            working_days_per_month=20,
            corridors=(Corridor(corridor_id="C1", x_m=0, y_m=9, width_m=30, height_m=2),),
        ),
        departments=(dept(1), dept(2), dept(3)),
        products=(
            Product(
                product_id="P1", name="p1", family="F1", demand_per_day=100, batch_size_units=10
            ),
            Product(
                product_id="P2", name="p2", family="F2", demand_per_day=40, batch_size_units=10
            ),
        ),
        routing=(
            route("R-P1-1", "P1", 1, "D01"),
            route("R-P1-2", "P1", 2, "D02"),
            route("R-P1-3", "P1", 3, "D03"),
            route("R-P2-1", "P2", 1, "D01"),
            route("R-P2-2", "P2", 2, "D03"),
        ),
        flows=(
            Flow(
                flow_id="FL1",
                product_id="P1",
                from_id="D01",
                to_id="D02",
                trips_per_day=10,
                units_per_trip=10,
                handling_cost_per_unit_m=0.5,
            ),
            Flow(
                flow_id="FL2",
                product_id="P1",
                from_id="D02",
                to_id="D03",
                trips_per_day=10,
                units_per_trip=10,
                handling_cost_per_unit_m=0.5,
            ),
            Flow(
                flow_id="FL3",
                product_id="P2",
                from_id="D01",
                to_id="D03",
                trips_per_day=2,
                units_per_trip=20,
                handling_cost_per_unit_m=0.25,
            ),
        ),
        relationships=(
            rel("D01", "D02", Closeness.A, "MATERIAL_FLOW"),
            rel("D01", "D03", Closeness.U, "NO_RELATION"),
            rel("D02", "D03", Closeness.A, "MATERIAL_FLOW"),
        ),
        slots=(
            Slot(slot_id="SL01", x_m=0, y_m=0, width_m=10, height_m=9, access_x_m=5, access_y_m=9),
            Slot(
                slot_id="SL02", x_m=10, y_m=0, width_m=10, height_m=9, access_x_m=15, access_y_m=9
            ),
            Slot(
                slot_id="SL03", x_m=0, y_m=11, width_m=10, height_m=9, access_x_m=5, access_y_m=11
            ),
        ),
        layouts=tuple(
            LayoutAssignment(layout_id="L-S0", scenario_id="S0", department_id=d, slot_id=s)
            for d, s in (("D01", "SL01"), ("D02", "SL02"), ("D03", "SL03"))
        ),
        resources=(),
    )


@pytest.fixture(scope="session")
def slp_config() -> SlpConfig:
    return load_slp_config(ROOT / "configs" / "slp.yaml")


@pytest.fixture(scope="session")
def dataset_expanded() -> FlowForgeDataset:
    """FF-SLP-002: 80 x 40 m plant with two spare slots."""
    return generate_dataset(load_plant_config(ROOT / "configs" / "plant_ff-slp-002.yaml"))
