# Architecture

FlowForge SLP is a **modular monolith**: one deployable package, `flowforge`, with domain modules
that communicate through explicit, versioned data contracts (`flowforge.core.schemas`).

```text
Presentation   app/ (Streamlit), flowforge.ui
Application    flowforge.reporting, scenario/experiment orchestration (future)
Domain         slp | geometry | optimization | simulation | analytics
Data           flowforge.data (generator, ingestion, export)   CSV / Parquet / DuckDB
Core           flowforge.core (schemas, units, config, provenance, validation)
```

| Module | Responsibility | Status |
|---|---|---|
| `core` | Pydantic schemas, units, YAML config models, hashing, cross-table validation | Implemented, tested |
| `data` | Synthetic generator, CSV/Parquet export with checksummed manifest, ingestion | Implemented, tested |
| `geometry` | Slot/layout feasibility with Shapely; read-only layout helpers (`layout.py`) | Partial (no routed distances) |
| `slp` | P-Q, From-To, flow-derived REL, space/assignment feasibility, relationship graph, diagnostics | Implemented, tested (Phase 2) |
| `optimization` | Objective, CRAFT, CP-SAT, exhaustive verifier, scenarios S0-S3 (S3 = relocation/cost frontier), S4 demand sensitivity (routed distances in `geometry/routing.py`) | Implemented, tested (Phase 3) |
| `simulation` | SimPy DES (`model.py`), replications, CRN, confidence intervals, paired differences (`experiment.py`) | Implemented, tested (Phase 4) |
| `analytics` | Study bundle (`study.py`), KPIs (`kpis.py`), guarded DuckDB (`store.py`) | Implemented, tested (Phase 5); financial KPIs (`financials.py`: investment, saving per year, payback) and app run settings (`runs.py`) |
| `reporting` | Power BI star schema, data dictionary, manifest (`export.py`), Markdown report (`report.py`) | Implemented, tested (Phase 5) |
| `ui` / `app/` | Streamlit pages (`ui/views`), Plotly charts, theme; `app/pages` are thin wrappers | Implemented, tested (Phase 5) |

## Rules
- `core` imports nothing from sibling modules. Domain modules import `core`; `slp` may use read-only `geometry.layout` helpers; `data` composes `core` and `geometry`.
- Simulation and optimization stay independent; the UI calls services and contains no engine.
- Experiments are immutable records (`Experiment`) holding config hash, seed set and model/schema versions.

## Reproducibility
Every random draw descends from `random_seed` via `numpy.random.SeedSequence.spawn`, one stream per
table. Timestamps in datasets come from configuration, never the wall clock, so exports are
byte-identical across runs (verified by `tests/integration/test_export_roundtrip.py` and CI).
