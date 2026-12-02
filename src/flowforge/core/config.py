"""Validated configuration models loaded from ``configs/*.yaml``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, field_validator, model_validator

from flowforge.core.schemas import (
    Closeness,
    Department,
    FFModel,
    Identifier,
    NonNegFloat,
    PlantSpec,
    PositiveFloat,
)

Range = tuple[float, float]


def _check_range(v: Range) -> Range:
    lo, hi = v
    if lo > hi:
        raise ValueError(f"range lower bound {lo} exceeds upper bound {hi}")
    return v


class BandSpec(FFModel):
    band_id: Identifier
    y_m: float
    height_m: PositiveFloat
    access_y_m: float
    department_order: tuple[Identifier, ...] = Field(min_length=1)


class ProductSpec(FFModel):
    product_id: Identifier
    name: str
    route: tuple[Identifier, ...] = Field(min_length=2)


class FamilySpec(FFModel):
    family_id: Identifier
    name: str
    demand_per_day_range: Range
    batch_size_units: int = Field(ge=1)
    units_per_trip: PositiveFloat
    handling_cost_per_unit_m_range: Range
    products: tuple[ProductSpec, ...] = Field(min_length=1)

    _ranges = field_validator("demand_per_day_range", "handling_cost_per_unit_m_range")(
        _check_range
    )


class OperationSpec(FFModel):
    process_time_min_per_unit: Range
    setup_time_min_per_batch: Range
    rework_rate: Range

    _ranges = field_validator(
        "process_time_min_per_unit", "setup_time_min_per_batch", "rework_rate"
    )(_check_range)


class ResourceSpec(FFModel):
    machines_per_department: dict[Identifier, int]
    operators_per_department: dict[Identifier, int]
    transporters: int = Field(ge=0)
    mtbf_h_range: Range
    mttr_h_range: Range

    _ranges = field_validator("mtbf_h_range", "mttr_h_range")(_check_range)


class RelationshipSpec(FFModel):
    a: Identifier
    b: Identifier
    closeness: Closeness
    reason_code: Identifier
    reason: str
    hard_constraint: bool = False
    min_separation_m: NonNegFloat | None = None


class PlantConfig(FFModel):
    dataset_id: Identifier
    random_seed: int = Field(ge=0)
    generated_at: str
    currency: str = Field(min_length=3, max_length=3)
    plant: PlantSpec
    departments: tuple[Department, ...]
    bands: tuple[BandSpec, ...]
    families: tuple[FamilySpec, ...] = Field(min_length=1)
    operations: dict[Identifier, OperationSpec]
    resources: ResourceSpec
    relationships: tuple[RelationshipSpec, ...] = ()

    @model_validator(mode="after")
    def _references(self) -> PlantConfig:
        ids = {d.department_id for d in self.departments}
        placed = [d for b in self.bands for d in b.department_order]
        if sorted(placed) != sorted(ids):
            raise ValueError("bands must place every department exactly once")
        if set(self.operations) != ids:
            raise ValueError("operations must be defined for every department")
        for fam in self.families:
            for prod in fam.products:
                unknown = set(prod.route) - ids
                if unknown:
                    raise ValueError(f"{prod.product_id}: unknown departments {sorted(unknown)}")
        return self


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a mapping at the top level")
    return data


def load_plant_config(path: Path) -> PlantConfig:
    return PlantConfig.model_validate(load_yaml(path))


# ------------------------------------------------------------------ placeholders for later phases
class OptimizationConfig(FFModel):
    """Parameters only; the optimization engines are not implemented in the Foundation phase."""

    random_seed: int = Field(ge=0)
    alpha_handling: NonNegFloat
    beta_relationship: NonNegFloat
    gamma_relocation: NonNegFloat
    solver_time_limit_s: PositiveFloat
    relationship_weights: dict[Closeness, float]


class SimulationConfig(FFModel):
    """Parameters only; the simulation engine is not implemented in the Foundation phase."""

    base_seed: int = Field(ge=0)
    replications: int = Field(ge=1)
    warmup_h: NonNegFloat
    horizon_h: PositiveFloat
    common_random_numbers: bool = True
