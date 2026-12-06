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
    transporter_speed_m_s: PositiveFloat | None = None  # dataset value (fictitious), schema 1.1.0
    transporter_load_unload_min: NonNegFloat | None = None
    transporter_mtbf_h_range: Range | None = None  # per vehicle (schema 1.2.0)
    transporter_mttr_h_range: Range | None = None
    mtbf_h_range: Range
    mttr_h_range: Range

    _ranges = field_validator("mtbf_h_range", "mttr_h_range")(_check_range)

    @model_validator(mode="after")
    def _vehicle_failures(self) -> ResourceSpec:
        if (self.transporter_mtbf_h_range is None) != (self.transporter_mttr_h_range is None):
            raise ValueError("transporter MTBF and MTTR ranges must be given together")
        for rng in (self.transporter_mtbf_h_range, self.transporter_mttr_h_range):
            if rng is not None:
                _check_range(rng)
        return self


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
    """Technical parameters of the solvers. They carry NO modelling assumption.

    The objective uses only dataset information (flows, costs per unit-metre, routed distances,
    hard separations). Weights, relocation prices and horizons are not part of the model.
    """

    random_seed: int = Field(ge=0)  # solver determinism
    solver_time_limit_s: PositiveFloat  # safety limit; status is reported when it binds
    cost_scale: int = Field(ge=1)  # CP-SAT integer scaling; rounding error bound is reported
    # Decision of the project owner, not a model parameter: the S3 frontier point carried forward
    # (at most this many relocated departments). None: no point selected.
    selected_relocation_budget: int | None = Field(default=None, ge=1)


def load_optimization_config(path: Path) -> OptimizationConfig:
    return OptimizationConfig.model_validate(load_yaml(path))


class SimulationConfig(FFModel):
    """Simulation protocol. Calendar and horizon come from the plant data unless overridden.

    Process variability, transport speed and similar quantities are NOT here: the data does not
    contain them (see ``SimOptions`` for optional what-if use).
    """

    base_seed: int = Field(ge=0)
    replications: int = Field(ge=1)  # protocol from the project blueprint
    warmup_h: NonNegFloat  # 0: terminating simulation from an empty plant
    common_random_numbers: bool = True
    confidence_level: float = Field(gt=0.0, lt=1.0, default=0.95)  # statistical convention
    horizon_h: PositiveFloat | None = None  # None: working_days_per_month x working h/day (data)
    working_hours_per_day: PositiveFloat | None = None  # None: shifts_per_day x shift_duration_h


def load_simulation_config(path: Path) -> SimulationConfig:
    return SimulationConfig.model_validate(load_yaml(path))
