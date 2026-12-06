# Data dictionary (schema version 1.3.0)

Change log: 1.3.0 adds optional `Department.relocation_cost` (USD, one-off) and `PlantSpec.relocation_project_cost` (USD, fictitious). 1.2.0 allows transporters to be single vehicles with `mtbf_h`/`mttr_h`. 1.1.0 adds optional `speed_m_s` and `load_unload_min` to transporter resources (fields optional; 1.0.0 files are rejected by the strict version check and must be regenerated with `scripts/generate_dataset.py`).

All tables are immutable Pydantic models in `src/flowforge/core/schemas.py` and are exported as CSV
and Parquet by `flowforge.data.export`. Units are encoded in field names. Currency is set in
provenance (`USD` in FF-SLP-001, synthetic).

| Table | Key | Fields (unit) |
|---|---|---|
| departments | department_id | name, area_m2 (m², nominal), width_m, height_m (m, footprint within 2% of nominal area), fixed |
| products | product_id | name, family, demand_per_day (units/day), batch_size_units (units) |
| routing | routing_id | product_id, operation_sequence (1..n), department_id, process_time_min_per_unit (min/unit), setup_time_min_per_batch (min/batch), rework_rate (fraction, [0,1)) |
| flows | flow_id | product_id, from_id, to_id, trips_per_day (trips/day), units_per_trip (units/trip), handling_cost_per_unit_m (currency per unit·m) |
| relationships | relation_id | department_a < department_b, closeness (A/E/I/O/U/X), reason_code, reason, source, reviewed, hard_constraint, min_separation_m (m) |
| slots | slot_id | x_m, y_m, width_m, height_m (m, lower-left origin), access_x_m, access_y_m (m, on slot boundary, on a corridor) |
| layouts | layout_id + department_id | scenario_id, slot_id |
| resources | resource_id | resource_type (machine/operator/transporter), department_id (None for plant-wide), capacity (count), mtbf_h, mttr_h (h, machines only), speed_m_s (m/s) and load_unload_min (min per move), transporters only |
| experiments | experiment_id | scenario_id, layout_id, config_hash (SHA-256), seed_set, model_version, schema_version, created_at, solver_params |
| simulation_results | result_id | experiment_id, replication_id, seed, metric, value, unit |
| plant.json | plant_id | width_m, height_m, shifts_per_day, shift_duration_h, working_days_per_month, corridors, obstacles |
| provenance.json | dataset_id | schema_version, random_seed, generated_at, generator(+version), config_hash, is_synthetic, currency, disclaimer, assumptions, units |

`experiments` and `simulation_results` are schema-only in this phase: no instances are produced
because no engine exists yet.

## Integrity rules enforced by validation
Unique IDs per table; all references resolve; routing sequences are 1..n; flows equal the
consecutive routing pairs and conserve demand (`trips_per_day × units_per_trip = demand_per_day`);
REL chart complete over all department pairs (warning otherwise); department area ≤ plant area;
slots inside the plant, disjoint, clear of corridors/obstacles and with access on a corridor;
layouts place every department exactly once, fit the slot, keep fixed departments, and respect hard
separations.

## Export manifest
`manifest.json` lists the SHA-256 and size of every exported file; `load_dataset` refuses data whose
checksums do not match.
