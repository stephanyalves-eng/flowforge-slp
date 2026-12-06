"""Explicit unit conventions.

FlowForge never stores a bare number: every physical or monetary field carries its unit as a
name suffix (``_m``, ``_m2``, ``_min``, ``_h``, ``_per_day`` ...). ``FIELD_UNITS`` documents
the convention and is copied into every dataset's provenance record.
"""

from __future__ import annotations

# Canonical unit vocabulary used across the code base and docs.
LENGTH = "m"
AREA = "m2"
TIME_MINUTES = "min"
TIME_HOURS = "h"
COUNT_UNITS = "units"

# field-name pattern -> unit description (documentation + provenance).
FIELD_UNITS: dict[str, str] = {
    "*_m": "metre",
    "*_m2": "square metre",
    "*_min": "minute",
    "*_h": "hour",
    "demand_per_day": "units/day",
    "batch_size_units": "units/batch",
    "units_per_trip": "units/trip",
    "trips_per_day": "trips/day",
    "process_time_min_per_unit": "min/unit",
    "setup_time_min_per_batch": "min/batch",
    "rework_rate": "fraction in [0, 1)",
    "handling_cost_per_unit_m": "currency/(unit*m)",
    "relocation_cost": "currency (one-off)",
    "relocation_project_cost": "currency (one-off)",
    "mtbf_h": "hours between failures",
    "mttr_h": "hours to repair",
}

# Relative tolerance between nominal department area and its rectangular footprint.
FOOTPRINT_AREA_TOLERANCE = 0.02
# Absolute geometric tolerance, in metres.
GEOM_EPS_M = 1e-6
