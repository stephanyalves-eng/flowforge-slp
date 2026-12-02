# Decision log

| # | Date | Decision | Rationale |
|---|---|---|---|
| 1 | 2026-12-02 | Project license MIT, holder "FlowForge SLP contributors" | Blueprint requires a LICENSE; MIT is permissive and compatible with all dependencies. **Needs owner confirmation.** |
| 2 | 2026-12-02 | `requires-python = ">=3.12,<3.13"` | Prompt mandates Python 3.12; the machine also has 3.14/3.15 and ortools/pyarrow wheel availability is safest on 3.12. |
| 3 | 2026-12-02 | uv installed with `pip install --user uv` (`py -3.12 -m uv`) | uv was not on PATH. |
| 4 | 2026-12-02 | Plant fully described in `configs/plant.yaml`; generator is a pure function of config | Reproducibility and auditability. |
| 5 | 2026-12-02 | Timestamps come from config, not wall clock | Byte-identical exports. |
| 6 | 2026-12-02 | Department footprints may deviate up to 2% from nominal area | 160 m² of slack and a corridor leave no room for exact rectangles on a 19 m band grid. |
| 7 | 2026-12-02 | Baseline slots = baseline departments' footprints | Guarantees a feasible S0; reduces freedom for later optimization (see limitations #4). |
| 8 | 2026-12-02 | Flows are per product and edge, with fractional `trips_per_day` | Keeps flow conservation exactly checkable. |
| 9 | 2026-12-02 | Geometry feasibility checks live in `geometry`, composed with core checks in `data.ingestion.validate_all` | Keeps `core` free of sibling imports. |
| 10 | 2026-12-02 | `git init` done locally; nothing committed | Blueprint expects a repository; commits left to the owner. |
