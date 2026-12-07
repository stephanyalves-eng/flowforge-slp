# FlowForge SLP

Industrial facility layout optimization using Systematic Layout Planning, mathematical
optimization, and discrete-event simulation.

**Status: Foundation + SLP engine + optimization + simulation (Phases 1-4).** Typed schemas, validation, a reproducible
synthetic dataset generator, the simplified SLP engine (From-To, REL, space feasibility,
diagnostics), docs, and CI exist. Routed distances, a data-only handling-cost objective, CRAFT, CP-SAT and the relocation/cost frontier exist (`scripts/run_optimization.py`, see `docs/validation-report.md`). A SimPy simulation of the scenarios (replications, common random numbers, paired differences) exists (`scripts/run_simulation.py`, see `docs/simulation-report.md`). Bottleneck what-if and S4 demand and cost sensitivity are in `docs/bottleneck-and-s4-report.md`; the vehicle travel (empty legs) study is in `docs/transport-study.md` (`scripts/run_transport_study.py`). Dispatch and waiting-point policies are compared in `docs/dispatch-study.md`. S3 is fixed at K3 (owner decision). A Streamlit app (7 pages, `uv run streamlit run app/Home.py`; build the study first with `scripts/build_study.py`), an analytics layer (DuckDB, KPIs) and a Power BI star-schema export (`scripts/export_dashboard.py`, specification in `docs/powerbi-spec.md`) exist. The Data Manager simulates any valid dataset with editable run settings, prices for investment and payback are fictitious dataset values (schema 1.3.0), and the app follows SA Design System 2.0. The Power BI report is generated under `dashboards/powerbi` (see its README). All data is **synthetic**; nothing here is a measurement of a real plant.

## Video walkthrough

[![Video walkthrough: FlowForge SLP](docs/media/video/flowforge-slp-portfolio-thumbnail.png)](docs/media/video/flowforge-slp-portfolio.mp4)

A 70-second narrated walkthrough of the problem, method, Streamlit app, findings and simulation check ([MP4](docs/media/video/flowforge-slp-portfolio.mp4), English subtitles in [SRT](docs/media/video/flowforge-slp-portfolio.en.srt) and [VTT](docs/media/video/flowforge-slp-portfolio.en.vtt)). The script, with the source of every figure, is in [docs/media/video](docs/media/video/flowforge-slp-portfolio-script.md). All data is synthetic.

## Quick start

```powershell
uv sync
uv run pytest
uv run python scripts/generate_dataset.py --out data/synthetic/FF-SLP-001
uv run python scripts/generate_dataset.py --config configs/plant_ff-slp-002.yaml --out data/synthetic/FF-SLP-002
uv run python scripts/run_slp.py
```

Quality gates: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest`.

## Screenshots

All data is synthetic and fictitious.

**Streamlit app** ([open the live app](https://flowforge-slp.streamlit.app/))

| | |
|---|---|
| ![Home](docs/images/app-home.png) | ![Layout Optimizer](docs/images/app-layout-optimizer.png) |
| Home | Layout Optimizer |
| ![Scenario Comparison](docs/images/app-scenario-comparison.png) | ![Simulation Lab](docs/images/app-simulation-lab.png) |
| Scenario Comparison | Simulation Lab |

**Power BI report** ([open the published report](https://app.powerbi.com/view?r=eyJrIjoiYmI3MjJjYmItZGI3MS00ZmY5LWFmZWYtYTdjYjVlYjgzYTMzIiwidCI6ImQ2OTBkMjc5LTMyY2YtNDFhMi04NGI5LTVjYWNmNWQxZTNkOSJ9); built from `dashboards/powerbi`)

| | |
|---|---|
| ![Home](docs/images/powerbi-home.jpg) | ![Executive summary](docs/images/powerbi-executive.jpg) |
| Home | Executive summary |
| ![Flow](docs/images/powerbi-flow.jpg) | ![Layout](docs/images/powerbi-layout.jpg) |
| Flow | Layout |
| ![Simulation](docs/images/powerbi-simulation.jpg) | ![Financial](docs/images/powerbi-financial.jpg) |
| Simulation | Financial |

## Documentation

- [Architecture](docs/architecture.md)
- [Data dictionary](docs/data-dictionary.md)
- [Mathematical model](docs/mathematical-model.md) · [Methodology](docs/methodology.md) · [Limitations](docs/limitations.md)
- [Audit report](docs/audit-report.md) · [Case study](docs/case-study.md) · [Changelog](CHANGELOG.md)
- [Dependency licenses](docs/licenses.md) · [Decision log](docs/decisions.md)
- Strategy: [Technical Blueprint](FlowForge_SLP_Technical_Blueprint.md)

Agents: see [AGENTS.md](AGENTS.md).
