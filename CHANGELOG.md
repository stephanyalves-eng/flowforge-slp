# Changelog

## 1.0.0

- Schema 1.3.0: fictitious relocation prices (`Department.relocation_cost`,
  `PlantSpec.relocation_project_cost`); investment, saving per year and simple payback in analytics,
  reports, the app and the Power BI export (`fact_financials`).
- Study bundles carry their own dataset; the Data Manager optimizes and simulates any valid dataset
  with validated run settings.
- Dispatch study beyond nearest vehicle: optional nearest-pickup queue rule; defaults unchanged.
- App restyled to SA Design System 2.0 (tokens, header, charts, Home cover).
- Power BI report generated from specifications under `dashboards/powerbi`; audit fixes to the DAX
  measures and the report generator.
- Simulation metric `transit_time_h_mean` (time a batch spends moving between departments); it separates the layouts where lead time cannot (audit finding F7).
- Phase 6: release audit (`docs/audit-report.md`), regression tests for reconciliation and
  independent financial recomputation, case study (`docs/case-study.md`).

## 0.1.0

Phases 1 to 5: foundation, SLP engine, geometry and optimization, SimPy simulation, Streamlit app,
analytics and Power BI export.
