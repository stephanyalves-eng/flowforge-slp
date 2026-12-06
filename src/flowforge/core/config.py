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


class SpareSlotSpec(FFModel):
    """An empty slot in the baseline, inserted before ``department_order[before_index]``
    (``before_index == len(department_order)`` appends it at the end of the band)."""

    width_m: PositiveFloat
    before_index: int = Field(ge=0)


class BandSpec(FFModel):
    band_id: Identifier
    y_m: float
    height_m: PositiveFloat
    access_y_m: float
    department_order: tuple[Identifier, ...] = Field(min_length=1)
    x_start_m: float = 0.0
    spare_slots: tuple[SpareSlotSpec, ...] = ()

    @model_validator(mode="after")
    def _spares_in_range(self) -> BandSpec:
        if any(s.before_index > len(self.department_order) for s in self.spare_slots):
            raise ValueError(f"{self.band_id}: spare slot before_index out of range")
        return self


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


# ------------------------------------------------------------------ SLP (Phase 2)
class FlowClosenessThresholds(FFModel):
    """Flow-derived closeness: symmetric flow / max symmetric flow, compared to these ratios.

    A >= a_ratio, E >= e_ratio, I >= i_ratio, O for any positive flow, U for none.
    These are configurable assumptions, not industry constants.
    """

    a_ratio: float = Field(gt=0, le=1)
    e_ratio: float = Field(gt=0, le=1)
    i_ratio: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def _ordered(self) -> FlowClosenessThresholds:
        if not self.a_ratio > self.e_ratio > self.i_ratio:
            raise ValueError("require a_ratio > e_ratio > i_ratio")
        return self


class ProximityThresholds(FFModel):
    """Slot-to-slot gaps (m) used by diagnostics. Configurable assumptions."""

    max_gap_a_m: NonNegFloat
    max_gap_e_m: NonNegFloat
    max_gap_i_m: NonNegFloat
    min_gap_x_m: NonNegFloat

    @model_validator(mode="after")
    def _ordered(self) -> ProximityThresholds:
        if not self.max_gap_a_m <= self.max_gap_e_m <= self.max_gap_i_m:
            raise ValueError("require max_gap_a_m <= max_gap_e_m <= max_gap_i_m")
        return self


class SlpConfig(FFModel):
    flow_thresholds: FlowClosenessThresholds
    proximity: ProximityThresholds
    relationship_weights: dict[Closeness, float]
    discrepancy_min_level_gap: int = Field(ge=1)
    dominant_flow_cumulative_share: float = Field(gt=0, le=1)
    abc_cumulative_shares: tuple[float, float]  # A up to first, B up to second, rest C

    @model_validator(mode="after")
    def _complete(self) -> SlpConfig:
        if set(self.relationship_weights) != set(Closeness):
            raise ValueError("relationship_weights must define A, E, I, O, U and X")
        lo, hi = self.abc_cumulative_shares
        if not 0 < lo < hi <= 1:
            raise ValueError("abc_cumulative_shares must satisfy 0 < first < second <= 1")
        return self


def load_slp_config(path: Path) -> SlpConfig:
    return SlpConfig.model_validate(load_yaml(path))


# ------------------------------------------------------------------ optimization (Phase 3)
class OptimizationConfig(FFModel):
    """Parameters of the layout optimization (CRAFT, CP-SAT, scenarios).

    The weights and cost assumptions are UNVALIDATED placeholders; use the sensitivity analysis
    before drawing conclusions. REL weights come from ``SlpConfig`` (single source).
    """

    random_seed: int = Field(ge=0)
    alpha_handling: NonNegFloat
    beta_relationship: NonNegFloat
    gamma_relocation: NonNegFloat
    solver_time_limit_s: PositiveFloat
    horizon_days: PositiveFloat  # days over which daily handling cost is accumulated
    relocation_cost_per_m2: NonNegFloat  # one-off currency per m2 of a relocated department
    low_disruption_max_relocations: int = Field(ge=0)  # S3: at most this many departments move
    craft_max_iterations: int = Field(ge=1)
    cost_scale: int = Field(ge=1)  # CP-SAT integer scaling of objective coefficients


def load_optimization_config(path: Path) -> OptimizationConfig:
    return OptimizationConfig.model_validate(load_yaml(path))


class SimulationConfig(FFModel):
    """Discrete-event simulation parameters. Values flagged 'placeholder' are NOT validated."""

    base_seed: int = Field(ge=0)
    replications: int = Field(ge=1)
    warmup_h: NonNegFloat  # working hours discarded from the start (0: terminating simulation)
    horizon_h: PositiveFloat  # working hours simulated (idle night hours are not modelled)
    common_random_numbers: bool = True
    working_hours_per_day: PositiveFloat  # shifts_per_day * shift_hours; converts demand/day
    process_time_cv: NonNegFloat  # placeholder: gamma coefficient of variation of process time
    transporter_speed_m_s: PositiveFloat  # placeholder
    load_unload_min: NonNegFloat  # placeholder: per move
    empty_return_factor: (
        NonNegFloat  # placeholder: empty-return time as a fraction of loaded travel
    )
    max_rework_attempts: int = Field(ge=0)  # cap on repeated processing per step
    confidence_level: float = Field(gt=0.0, lt=1.0, default=0.95)


def load_simulation_config(path: Path) -> SimulationConfig:
    return SimulationConfig.model_validate(load_yaml(path))
