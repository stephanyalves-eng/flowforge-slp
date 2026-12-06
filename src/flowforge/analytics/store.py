"""DuckDB access to the study tables: registered read-only views and a guarded SELECT runner."""

from __future__ import annotations

import re

import duckdb
import pandas as pd

from flowforge.analytics.study import Study

MAX_ROWS = 10_000
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|export|import|install|load|"
    r"pragma|call|set|read_csv|read_parquet|read_json|glob)\b",
    re.IGNORECASE,
)

CANNED_QUERIES: dict[str, str] = {
    "Scenarios by planned cost": (
        "SELECT scenario_id, handling_cost_per_day, relative_to_baseline, relocated_departments, "
        "relocated_area_m2 FROM scenarios ORDER BY handling_cost_per_day"
    ),
    "Simulated lead time (mean and CI)": (
        "SELECT scenario_id, mean, ci_low, ci_high FROM simulation_summary "
        "WHERE metric = 'lead_time_h_mean' ORDER BY scenario_id"
    ),
    "Costliest flows in the selected layout": (
        "SELECT f.from_id, f.to_id, f.units_per_day, f.routed_distance_m, "
        "f.handling_cost_per_day FROM flow_costs f JOIN scenarios s USING (scenario_id) "
        "WHERE s.selected ORDER BY f.handling_cost_per_day DESC LIMIT 10"
    ),
}


def connect(study: Study) -> duckdb.DuckDBPyConnection:
    """In-memory connection with every study table registered; external access is disabled."""
    con = duckdb.connect(":memory:", config={"enable_external_access": False})
    for name, df in study.tables.items():
        con.register(name, df)
    return con


def check_select(sql: str) -> str:
    """Return the statement if it is one read-only SELECT/WITH query, else raise ValueError."""
    stmt = sql.strip().rstrip(";").strip()
    if not stmt:
        raise ValueError("empty query")
    if ";" in stmt:
        raise ValueError("only one statement is allowed")
    if not re.match(r"^(select|with)\b", stmt, re.IGNORECASE):
        raise ValueError("only SELECT queries are allowed")
    if _FORBIDDEN.search(stmt):
        raise ValueError("the query uses a keyword that is not allowed (read-only access)")
    return stmt


def run_select(con: duckdb.DuckDBPyConnection, sql: str, limit: int = MAX_ROWS) -> pd.DataFrame:
    stmt = check_select(sql)
    return con.execute(f"SELECT * FROM ({stmt}) AS q LIMIT {int(limit)}").fetchdf()
