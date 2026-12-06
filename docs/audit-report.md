# Release audit (Phase 6)

> **SYNTHETIC (fictitious) data.** Nothing in this report is a measurement of a real plant.
> Evidence below comes from commands run on 2026-12-06; reproduce them as listed.

## Scope and method

The audit follows the module list of the blueprint (Prompt 06). Each area names the evidence that
supports it. Tests that recompute a figure from raw data, instead of reading the value under test,
are in `tests/regression/test_release_audit.py`.

| Area | Evidence | Result |
|---|---|---|
| Data integrity and schema contracts | `tests/unit/test_validation.py`, `test_schemas.py`; strict versioned schema (1.3.0); manifest SHA-256 | Pass |
| Units and conversions | unit names in field names; `core/units.py`; hand-calculated tests (cost, distance, calendar) | Pass |
| SLP method and relationships | `tests/unit/test_slp_*.py`; qualitative REL kept apart from flow-derived ones | Pass |
| Geometry and routed distance | `tests/unit/test_routing.py` (hand-calculated, obstacles, corridors); 0 geometry issues in all scenarios | Pass |
| CRAFT and CP-SAT | `test_optimization.py`: CP-SAT equals exhaustive enumeration on tiny and generated instances; CRAFT accepts only improvements | Pass |
| Solver status and claims | `test_optimality_claims_are_honest`; claim is `proven_optimal_scaled_model` only for CP-SAT, CRAFT is `local_optimum_only` | Pass |
| Simulation logic | `test_simulation.py`: M/M/1 theory, rework, failures, conservation, determinism, CRN | Pass |
| Statistics | hand-calculated t-intervals, paired differences on shared seeds | Pass |
| Financial figures | hand-calculated K3 case plus recomputation from raw prices for every scenario (`test_financials_recomputed_from_the_dataset`) | Pass |
| BI export | star-schema integrity, flow cost reconciles with scenario totals, committed export matches its manifest | Pass |
| Power BI report | DAX measures executed in Power BI Desktop through the modeling server; Focus values match the Python values (`dashboards/powerbi/VALIDATION.md`); all seven pages reviewed on screen | Pass, see findings F1 to F4 |
| Security | upload zip-slip and size limit tested; DuckDB read-only single SELECT; HTML output escaped; `pip-audit` on `uv.lock`: no known vulnerabilities | Pass |
| Licenses | `pip-licenses` on the environment: MIT, BSD, Apache-2.0, PSF; MPL-2.0 only for `hypothesis` (dev), `certifi` and `pathspec` (not modified or bundled); no GPL | Pass |
| CI | Ruff, format, Mypy, tests with coverage and dataset reproducibility on Linux and Windows | Pass |

## Findings

Severity follows the blueprint scale. All findings below were corrected unless marked open.

| ID | Severity | Finding | Evidence | Status |
|---|---|---|---|---|
| F1 | High | Power BI "Focus" measures used a measure as a `CALCULATE` filter shortcut, which Desktop rejects; every report page failed | DAX error "PLACEHOLDER ... table filter expression" on 28 measures | Corrected (variable before `CALCULATE`), guarded by a test |
| F2 | High | `Lead Time Diff Significant` took `MAX` of a Boolean column | DAX error "MAX cannot work with values of type Boolean" | Corrected (count of rows) |
| F3 | Medium | `Is Relocated` named a variable `Current` (reserved), so the Layout page and `Moved Cost` failed | DAX `SYNTAXERROR` | Corrected |
| F4 | Medium | The report generator left visuals of earlier builds on disk, hidden behind new ones; titles with a comma were cut by the YAML parser | stale `tableEx` visuals found in Desktop | Corrected: generator prunes stale files, `check_report.py` rejects stray keys |
| F5 | Medium | The study bundle depended on the dataset path; a study could be read against another dataset | `load_study` resolved `data/synthetic/<id>` | Corrected: the bundle carries `dataset/`, hash checked on load |
| F6 | Low | Docs said the dataset had no investment data and that uploaded datasets were not simulated | `docs/limitations.md`, `decisions.md` | Corrected |
| F7 | Low | Simulated lead time is the same (27.10 h) for every layout; intervals overlap | `fact_simulation_summary` | Explained and measured: new metric `transit_time_h_mean` separates the layouts (S2 -1.0 min, S3-K3 -0.8 min per batch, intervals exclude 0) while transit is under 1% of lead time; lead time itself cannot differ because queueing at the overloaded departments dominates |

## Reproduction

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov
uv run python scripts/build_study.py
uv run python scripts/export_dashboard.py
uv tool run pip-audit -r requirements-from-lock.txt --no-deps --disable-pip
```

`requirements-from-lock.txt` is made with `uv export --no-hashes --frozen -o requirements-from-lock.txt`.

## Remaining limitations

See `docs/limitations.md`. The main ones for a reader of the results:

- All inputs are synthetic; prices, speeds, failures and demand are assumptions.
- The plant is overloaded at assembly and surface treatment, so lead time, queue and WIP depend on
  the 320 h horizon and are not steady-state values.
- Layouts change handling cost, vehicle distance and batch transit time, but not simulated lead time
  (transit is under 1% of it). The case for relocation rests on cost and distance, with payback from
  fictitious prices.
- Payback is simple and undiscounted and ignores downtime during the move.
- CP-SAT optimality holds for the stated integer-scaled model only; CRAFT is a local optimum.
- The report was opened and reviewed in Power BI Desktop; it is not published to the
  Power BI service.

## Release readiness decision

Ready to publish as a **portfolio and educational release** (v1.0) on synthetic data, with the
limits above stated next to the results. Not a claim of industrial performance or production use.
Publishing (tag, GitHub release, case study) is left to the project owner.
