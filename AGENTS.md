# AGENTS.md — rules for AI coding agents (Claude Code, Codex, others)

FlowForge SLP: industrial layout optimization (SLP + CP-SAT/CRAFT) and discrete-event simulation.
Strategy lives in `FlowForge_SLP_Technical_Blueprint.md`; this file is the shared operating contract.

## Mandatory rules
1. Never invent results of simulation, optimization or tests. Report only what was executed.
   Model parameters must come from the dataset (or be derived from it exactly); remove values the
   data does not support instead of tuning them (see `docs/parameter-audit.md`).
2. Never change acceptance criteria or expected values just to make tests pass.
3. Synthetic data is never presented as real measurement. Keep `Provenance.is_synthetic` and disclaimers.
4. Never claim optimality without solver proof. Heuristic or feasible solutions are labelled as such.
5. Never relax hard safety or geometric constraints silently.
6. Never change comparison parameters (seeds, demand, shifts, capacities) without recording it.
7. No paid dependencies or licenses incompatible with MIT without human approval; update `docs/licenses.md`.
8. Record decisions in `docs/decisions.md` and limitations in `docs/limitations.md`.

## Setup and quality gates
```powershell
uv sync --python 3.12
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```
All four must pass before declaring work done. Run the relevant tests after each module.

## Architecture (modular monolith)
`src/flowforge/`: `core` (schemas, units, config, provenance, validation), `data`, `slp`, `geometry`,
`optimization`, `simulation`, `analytics`, `reporting`, `ui`. See `docs/architecture.md`.
- Dependency direction: `core` <- domain modules <- `data` / `reporting` / `ui` / `app`. `core` imports nothing from siblings.
- Simulation logic must stay separate from layout optimization.
- The UI must not contain its own optimization or simulation engine.

## Conventions
- Python 3.12, strict mypy, Ruff (line length 100). Pydantic models are frozen with `extra="forbid"`.
- Units are part of field names (`_m`, `_m2`, `_min`, `_h`, `_per_day`). Never store a bare number.
- All randomness flows from a recorded seed through `numpy.random.SeedSequence`; no global RNG, no wall-clock in data.
- Add tests with every module (`tests/{unit,integration,property,regression}`).
- Qualitative REL judgments stay separate from flow-derived recommendations (`RelationshipSource`).
- The SLP relationship diagram is not a feasible geometric layout.

## Division of work (from the blueprint)
Claude Code: architecture, data, SLP, SimPy, Streamlit, docs. Codex: CRAFT/CP-SAT, BI exports,
regression and audit. Use separate branches/tasks with non-overlapping files.

## Scope status
Phases 1-6 done (foundation, SLP engine, optimization, SimPy simulation with replications and CRN, Streamlit app, analytics, Power BI report and export, release audit and case study).
The v1.0 tag and GitHub release are NOT created; the project owner decides when to publish (see `docs/audit-report.md`, `CHANGELOG.md`).
