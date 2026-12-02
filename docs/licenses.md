# Dependency licenses

Verified on 2026-12-02 from installed package metadata with `pip-licenses`
(`uv run pip-licenses --format=csv --packages <name>...`) against the versions in `uv.lock`.
Only direct dependencies are listed; transitive dependencies are not yet audited.

| Package | Version | License (as reported) | Scope |
|---|---|---|---|
| pydantic | 2.14.4 | MIT | runtime |
| pandas | 3.1.2 | BSD-3-Clause | runtime |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | runtime |
| pyarrow | 26.0.1 | Apache-2.0 | runtime |
| scipy | 1.18.1 | BSD-3-Clause | runtime |
| shapely | 2.2.0 | BSD-3-Clause | runtime |
| networkx | 3.7 | BSD-3-Clause | runtime |
| ortools | 9.15.6755 | Apache-2.0 | runtime |
| simpy | 4.1.2 | MIT | runtime |
| streamlit | 1.68.0 | Apache-2.0 | runtime |
| plotly | 7.2.0 | MIT | runtime |
| duckdb | 2.0.1 | MIT | runtime |
| PyYAML | 6.0.4 | MIT | runtime |
| pytest / pytest-cov | 9.2.0 / 7.1.0 | MIT | dev |
| hypothesis | 6.170.27 | **MPL-2.0** | dev only (not redistributed) |
| ruff | 0.17.6 | MIT | dev |
| mypy | 2.4.1 | MIT | dev |
| pandas-stubs | 3.1.0.261029 | BSD-3-Clause | dev |
| types-PyYAML | 6.0.12.20261122 | Apache-2.0 | dev |
| pip-licenses | 6.0.0 | MIT | dev |

All are free/open-source. Hypothesis (MPL-2.0, weak file-level copyleft) is used only in tests and is
not bundled. The project itself is MIT-licensed (project owner may change this; see decisions).
Note: the scipy metadata field contains the full license text; its SPDX identifier is BSD-3-Clause.
