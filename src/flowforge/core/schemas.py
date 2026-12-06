"""Typed, versioned data contracts shared by every FlowForge module.

Conventions
-----------
* Every field that carries a physical or monetary quantity has its unit in the field name.
* Models are immutable (``frozen``) and reject unknown fields (``extra="forbid"``).
* Cross-table integrity (references, conservation, geometry) is checked in
  :mod:`flowforge.core.validation` and :mod:`flowforge.geometry.constraints`, not here.
"""

from __future__ import annotations

import math
import re
from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from flowforge.core.units import FOOTPRINT_AREA_TOLERANCE, GEOM_EPS_M

SCHEMA_VERSION = "1.3.0"

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
PositiveFloat = Annotated[float, Field(gt=0, allow_inf_nan=False)]
NonNegFloat = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Coordinate = Annotated[float, Field(allow_inf_nan=False)]
Probability = Annotated[float, Field(ge=0, lt=1, allow_inf_nan=False)]


class FFModel(BaseModel):
    """Base class: immutable, strict about unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


# --------------------------------------------------------------------------- geometry basics
class Rect(FFModel):
    """Axis-aligned rectangle; origin is its lower-left corner. Units: metres."""

    x_m: Coordinate
    y_m: Coordinate
    width_m: PositiveFloat
    height_m: PositiveFloat

    @property
    def x2_m(self) -> float:
        return self.x_m + self.width_m

    @property
    def y2_m(self) -> float:
        return self.y_m + self.height_m

    @property
    def area_m2(self) -> float:
        return self.width_m * self.height_m


class Corridor(Rect):
    corridor_id: Identifier


class Obstacle(Rect):
    obstacle_id: Identifier


class PlantSpec(FFModel):
    plant_id: Identifier
    name: str
    width_m: PositiveFloat
    height_m: PositiveFloat
    shifts_per_day: int = Field(ge=1, le=4)
    shift_duration_h: PositiveFloat
    working_days_per_month: int = Field(ge=1, le=31)
    # one-off cost of a relocation project (engineering, project management, commissioning);
    # incurred when at least one department moves (schema 1.3.0, fictitious)
    relocation_project_cost: NonNegFloat | None = None
    corridors: tuple[Corridor, ...] = ()
    obstacles: tuple[Obstacle, ...] = ()

    @property
    def area_m2(self) -> float:
        return self.width_m * self.height_m

    @model_validator(mode="after")
    def _shift_fits_day(self) -> PlantSpec:
        if self.shifts_per_day * self.shift_duration_h > 24 + GEOM_EPS_M:
            raise ValueError("shifts_per_day * shift_duration_h exceeds 24 h")
        return self


# --------------------------------------------------------------------------- core tables
class Department(FFModel):
    department_id: Identifier
    name: str = Field(min_length=1)
    area_m2: PositiveFloat  # nominal requirement
    width_m: PositiveFloat  # rectangular footprint used for geometric placement
    height_m: PositiveFloat
    fixed: bool = False  # True: cannot be moved from its baseline slot
    # one-off cost of moving this department (dismantle, transport, reinstall, utilities),
    # currency (schema 1.3.0, fictitious)
    relocation_cost: NonNegFloat | None = None

    @model_validator(mode="after")
    def _footprint_matches_area(self) -> Department:
        footprint = self.width_m * self.height_m
        if abs(footprint - self.area_m2) > FOOTPRINT_AREA_TOLERANCE * self.area_m2:
            raise ValueError(
                f"{self.department_id}: footprint {footprint:.2f} m2 deviates from nominal "
                f"{self.area_m2:.2f} m2 by more than {FOOTPRINT_AREA_TOLERANCE:.0%}"
            )
        return self


class Product(FFModel):
    product_id: Identifier
    name: str
    family: Identifier
    demand_per_day: PositiveFloat  # units/day
    batch_size_units: int = Field(ge=1)


class RoutingStep(FFModel):
    routing_id: Identifier
    product_id: Identifier
    operation_sequence: int = Field(ge=1)
    department_id: Identifier
    process_time_min_per_unit: NonNegFloat
    setup_time_min_per_batch: NonNegFloat
    rework_rate: Probability = 0.0


class Flow(FFModel):
    """Directed material flow of one product between two consecutive departments."""

    flow_id: Identifier
    product_id: Identifier
    from_id: Identifier
    to_id: Identifier
    trips_per_day: PositiveFloat
    units_per_trip: PositiveFloat
    handling_cost_per_unit_m: NonNegFloat  # currency / (unit * metre)

    @property
    def units_per_day(self) -> float:
        return self.trips_per_day * self.units_per_trip

    @model_validator(mode="after")
    def _no_self_loop(self) -> Flow:
        if self.from_id == self.to_id:
            raise ValueError("flow from_id and to_id must differ")
        return self


class Closeness(StrEnum):
    A = "A"  # absolutely necessary
    E = "E"  # especially important
    I = "I"  # important  # noqa: E741
    O = "O"  # ordinary  # noqa: E741
    U = "U"  # unimportant
    X = "X"  # undesirable


class RelationshipSource(StrEnum):
    QUALITATIVE = "qualitative"  # engineering judgment (kept separate from...)
    FLOW_DERIVED = "flow_derived"  # ...recommendations computed from flows


class Relationship(FFModel):
    relation_id: Identifier
    department_a: Identifier
    department_b: Identifier
    closeness: Closeness
    reason_code: Identifier
    reason: str = Field(min_length=1)
    source: RelationshipSource = RelationshipSource.QUALITATIVE
    reviewed: bool = False  # human review flag; generator output is never pre-reviewed
    hard_constraint: bool = False
    min_separation_m: PositiveFloat | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Relationship:
        if self.department_a == self.department_b:
            raise ValueError("relationship needs two distinct departments")
        if self.department_a > self.department_b:
            raise ValueError("department_a must sort before department_b (canonical order)")
        if self.hard_constraint:
            if self.closeness is not Closeness.X:
                raise ValueError("only X relationships can be hard constraints")
            if self.min_separation_m is None:
                raise ValueError("hard constraint requires min_separation_m")
        elif self.min_separation_m is not None:
            raise ValueError("min_separation_m is only valid for hard constraints")
        return self


class Slot(FFModel):
    slot_id: Identifier
    x_m: Coordinate
    y_m: Coordinate
    width_m: PositiveFloat
    height_m: PositiveFloat
    access_x_m: Coordinate
    access_y_m: Coordinate

    @property
    def rect(self) -> Rect:
        return Rect(x_m=self.x_m, y_m=self.y_m, width_m=self.width_m, height_m=self.height_m)

    @model_validator(mode="after")
    def _access_on_boundary(self) -> Slot:
        r = self.rect
        eps = GEOM_EPS_M
        inside = r.x_m - eps <= self.access_x_m <= r.x2_m + eps
        inside = inside and r.y_m - eps <= self.access_y_m <= r.y2_m + eps
        on_edge = (
            math.isclose(self.access_x_m, r.x_m, abs_tol=eps)
            or math.isclose(self.access_x_m, r.x2_m, abs_tol=eps)
            or math.isclose(self.access_y_m, r.y_m, abs_tol=eps)
            or math.isclose(self.access_y_m, r.y2_m, abs_tol=eps)
        )
        if not (inside and on_edge):
            raise ValueError(f"{self.slot_id}: access point must lie on the slot boundary")
        return self


class LayoutAssignment(FFModel):
    """One row of a layout: department placed in a slot."""

    layout_id: Identifier
    scenario_id: Identifier
    department_id: Identifier
    slot_id: Identifier


class ResourceType(StrEnum):
    MACHINE = "machine"
    OPERATOR = "operator"
    TRANSPORTER = "transporter"


class Resource(FFModel):
    resource_id: Identifier
    resource_type: ResourceType
    department_id: Identifier | None = None  # None: plant-wide (transporters)
    capacity: int = Field(ge=1)  # concurrent units the resource can serve
    mtbf_h: PositiveFloat | None = None
    mttr_h: PositiveFloat | None = None
    speed_m_s: PositiveFloat | None = None  # transporters only (schema 1.1.0)
    load_unload_min: NonNegFloat | None = None  # transporters only: per move (schema 1.1.0)

    @model_validator(mode="after")
    def _failure_params(self) -> Resource:
        if self.resource_type is not ResourceType.TRANSPORTER and (
            self.speed_m_s is not None or self.load_unload_min is not None
        ):
            raise ValueError("speed_m_s and load_unload_min are only supported for transporters")
        if (self.mtbf_h is None) != (self.mttr_h is None):
            raise ValueError("mtbf_h and mttr_h must be provided together")
        if self.resource_type is ResourceType.OPERATOR and self.mtbf_h is not None:
            raise ValueError("failure parameters are not supported for operators")
        if (
            self.resource_type is ResourceType.TRANSPORTER
            and self.mtbf_h is not None
            and self.capacity != 1
        ):
            raise ValueError("a transporter with failure parameters is a single vehicle")
        if self.resource_type is not ResourceType.TRANSPORTER and self.department_id is None:
            raise ValueError("machines and operators must belong to a department")
        return self


# --------------------------------------------------------------------------- experiments
class Experiment(FFModel):
    """Immutable record of one experiment configuration (frozen by construction)."""

    experiment_id: Identifier
    scenario_id: Identifier
    layout_id: Identifier
    config_hash: Sha256Hex
    seed_set: tuple[int, ...] = Field(min_length=1)
    model_version: str = Field(min_length=1)
    schema_version: str = SCHEMA_VERSION
    created_at: str
    solver_params: dict[str, Any] = Field(default_factory=dict)

    @field_validator("seed_set")
    @classmethod
    def _unique_seeds(cls, v: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(v)) != len(v):
            raise ValueError("seed_set must not contain duplicates")
        if any(s < 0 for s in v):
            raise ValueError("seeds must be non-negative")
        return v


class SimulationResult(FFModel):
    result_id: Identifier
    experiment_id: Identifier
    replication_id: int = Field(ge=0)
    seed: int = Field(ge=0)
    metric: Identifier
    value: float = Field(allow_inf_nan=False)
    unit: str = Field(min_length=1)


# --------------------------------------------------------------------------- provenance
_ISO_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class Provenance(FFModel):
    dataset_id: Identifier
    schema_version: str = SCHEMA_VERSION
    random_seed: int = Field(ge=0)
    generated_at: str
    generator: str
    generator_version: str
    config_hash: Sha256Hex
    is_synthetic: bool = True
    currency: str = Field(min_length=3, max_length=3)
    disclaimer: str = (
        "Synthetic data generated from documented assumptions. "
        "It is NOT a measurement of any real facility."
    )
    assumptions: tuple[str, ...] = ()
    units: dict[str, str] = Field(default_factory=dict)

    @field_validator("generated_at")
    @classmethod
    def _iso_utc(cls, v: str) -> str:
        if not _ISO_UTC.match(v):
            raise ValueError("generated_at must be ISO-8601 UTC like 2026-01-31T00:00:00Z")
        return v


class FlowForgeDataset(FFModel):
    """The complete input bundle for the SLP / optimization / simulation modules."""

    provenance: Provenance
    plant: PlantSpec
    departments: tuple[Department, ...]
    products: tuple[Product, ...]
    routing: tuple[RoutingStep, ...]
    flows: tuple[Flow, ...]
    relationships: tuple[Relationship, ...]
    slots: tuple[Slot, ...]
    layouts: tuple[LayoutAssignment, ...]
    resources: tuple[Resource, ...]
