from __future__ import annotations

from collections import defaultdict

import pytest

from flowforge.core.config import PlantConfig
from flowforge.core.schemas import SCHEMA_VERSION, Closeness, FlowForgeDataset, ResourceType
from flowforge.data.generator import generate_dataset


def test_facility_shape(dataset: FlowForgeDataset) -> None:
    assert dataset.plant.area_m2 == pytest.approx(2400.0)
    assert len(dataset.departments) == 10
    assert sum(d.area_m2 for d in dataset.departments) == pytest.approx(2240.0)
    assert len({p.family for p in dataset.products}) == 3
    assert len(dataset.slots) == 10
    assert len(dataset.relationships) == 45  # all C(10, 2) pairs


def test_provenance(dataset: FlowForgeDataset) -> None:
    p = dataset.provenance
    assert p.is_synthetic
    assert p.schema_version == SCHEMA_VERSION
    assert p.random_seed == 20261122
    assert len(p.config_hash) == 64
    assert "NOT a measurement" in p.disclaimer
    assert p.units  # explicit units recorded


def test_deterministic_for_same_seed(plant_config: PlantConfig) -> None:
    assert generate_dataset(plant_config) == generate_dataset(plant_config)


def test_different_seed_changes_random_fields(plant_config: PlantConfig) -> None:
    other = generate_dataset(plant_config.model_copy(update={"random_seed": 1}))
    base = generate_dataset(plant_config)
    assert [p.demand_per_day for p in other.products] != [p.demand_per_day for p in base.products]
    assert other.provenance.random_seed == 1


def test_demand_within_configured_ranges(
    dataset: FlowForgeDataset, plant_config: PlantConfig
) -> None:
    ranges = {f.family_id: f.demand_per_day_range for f in plant_config.families}
    for p in dataset.products:
        lo, hi = ranges[p.family]
        assert lo <= p.demand_per_day <= hi


def test_flow_conservation_per_product(dataset: FlowForgeDataset) -> None:
    demand = {p.product_id: p.demand_per_day for p in dataset.products}
    for f in dataset.flows:
        assert f.units_per_day == pytest.approx(demand[f.product_id])


def test_routes_start_at_receiving_and_end_at_shipping(dataset: FlowForgeDataset) -> None:
    route: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for r in dataset.routing:
        route[r.product_id].append((r.operation_sequence, r.department_id))
    for steps in route.values():
        ordered = [d for _, d in sorted(steps)]
        assert ordered[0] == "D01"
        assert ordered[-1] == "D10"


def test_rel_chart_has_hard_safety_exclusion(dataset: FlowForgeDataset) -> None:
    hard = [r for r in dataset.relationships if r.hard_constraint]
    assert [(r.department_a, r.department_b) for r in hard] == [("D05", "D09")]
    assert hard[0].closeness is Closeness.X
    assert all(not r.reviewed for r in dataset.relationships)


def test_resources(dataset: FlowForgeDataset) -> None:
    assert {r.resource_type for r in dataset.resources} == set(ResourceType)
    machines = [r for r in dataset.resources if r.resource_type is ResourceType.MACHINE]
    assert machines
    assert all(r.mtbf_h is not None for r in machines)
