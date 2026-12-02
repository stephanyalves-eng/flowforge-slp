from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from flowforge.core.schemas import (
    Closeness,
    Department,
    Experiment,
    Flow,
    Relationship,
    Resource,
    ResourceType,
    SimulationResult,
    Slot,
)


def test_department_footprint_must_match_area() -> None:
    Department(department_id="D01", name="x", area_m2=100, width_m=10, height_m=10)
    with pytest.raises(ValidationError, match="deviates"):
        Department(department_id="D01", name="x", area_m2=100, width_m=10, height_m=11)


def test_models_are_frozen_and_forbid_extras() -> None:
    d = Department(department_id="D01", name="x", area_m2=100, width_m=10, height_m=10)
    with pytest.raises(ValidationError):
        d.name = "y"  # type: ignore[misc]
    bad: dict[str, Any] = {
        "department_id": "D01",
        "name": "x",
        "area_m2": 100,
        "width_m": 10,
        "height_m": 10,
        "bogus": 1,
    }
    with pytest.raises(ValidationError):
        Department(**bad)


def test_flow_rejects_self_loop_and_nonpositive_trips() -> None:
    base: dict[str, Any] = {
        "flow_id": "F1",
        "product_id": "P1",
        "from_id": "D01",
        "to_id": "D02",
        "trips_per_day": 2,
        "units_per_trip": 5,
        "handling_cost_per_unit_m": 0.1,
    }
    assert Flow(**base).units_per_day == 10
    with pytest.raises(ValidationError):
        Flow(**{**base, "to_id": "D01"})
    with pytest.raises(ValidationError):
        Flow(**{**base, "trips_per_day": 0})


def test_relationship_hard_constraint_rules() -> None:
    kw: dict[str, Any] = {
        "relation_id": "R",
        "department_a": "D01",
        "department_b": "D02",
        "reason_code": "X1",
        "reason": "r",
    }
    with pytest.raises(ValidationError, match="only X"):
        Relationship(**kw, closeness=Closeness.A, hard_constraint=True, min_separation_m=5)
    with pytest.raises(ValidationError, match="requires min_separation_m"):
        Relationship(**kw, closeness=Closeness.X, hard_constraint=True)
    with pytest.raises(ValidationError, match="canonical"):
        Relationship(**{**kw, "department_a": "D02", "department_b": "D01"}, closeness=Closeness.U)


def test_slot_access_must_be_on_boundary() -> None:
    kw: dict[str, Any] = {"slot_id": "S1", "x_m": 0, "y_m": 0, "width_m": 10, "height_m": 10}
    Slot(**kw, access_x_m=5, access_y_m=10)
    with pytest.raises(ValidationError, match="boundary"):
        Slot(**kw, access_x_m=5, access_y_m=5)


def test_resource_rules() -> None:
    with pytest.raises(ValidationError):
        Resource(resource_id="R", resource_type=ResourceType.MACHINE, capacity=1)
    with pytest.raises(ValidationError, match="together"):
        Resource(
            resource_id="R",
            resource_type=ResourceType.MACHINE,
            department_id="D01",
            capacity=1,
            mtbf_h=10,
        )


def test_experiment_seed_set_rules() -> None:
    kw: dict[str, Any] = {
        "experiment_id": "E1",
        "scenario_id": "S0",
        "layout_id": "L",
        "config_hash": "a" * 64,
        "model_version": "0",
        "created_at": "2026-01-01T00:00:00Z",
    }
    Experiment(**kw, seed_set=(1, 2, 3))
    with pytest.raises(ValidationError):
        Experiment(**kw, seed_set=(1, 1))
    with pytest.raises(ValidationError):
        Experiment(**kw, seed_set=())
    with pytest.raises(ValidationError):
        Experiment(**{**kw, "config_hash": "xyz"}, seed_set=(1,))


def test_simulation_result_rejects_nan() -> None:
    kw: dict[str, Any] = {
        "result_id": "r",
        "experiment_id": "E",
        "replication_id": 0,
        "seed": 1,
        "metric": "m",
        "unit": "u",
    }
    SimulationResult(**kw, value=1.5)
    with pytest.raises(ValidationError):
        SimulationResult(**kw, value=float("nan"))
