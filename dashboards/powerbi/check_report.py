"""Static checks of the Power BI report specification (no Power BI Desktop needed).

    python dashboards/powerbi/check_report.py

Verifies that every ``Table[Column]`` and measure used by a page exists in the model spec / DAX,
that every model column exists in the exported CSV, that visuals stay inside the 1280 x 720 canvas
and that every visual has alt text. Returns the list of problems (empty when sound).
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
EXPORT = HERE.parent / "exports" / "ff-slp-002"
NO_ALT = {"textbox"}


def measures() -> set[str]:
    text = (HERE / "dax" / "measures.dax").read_text(encoding="utf-8")
    return {m.strip() for m in re.findall(r"^// MEASURE \| name: ([^|]+?) \|", text, flags=re.M)}


KNOWN_KEYS = {
    "id",
    "type",
    "title",
    "text",
    "heading",
    "columns",
    "measures",
    "pos",
    "alt",
    "mode",
    "top_n",
    "order_by",
    "tooltip_measures",
    "visual_filter",
    "sort_column",
    "zero_baseline",
    "color_measure",
}


def check(export: Path = EXPORT) -> list[str]:
    spec = yaml.safe_load((HERE / "model" / "model_spec.yaml").read_text(encoding="utf-8"))
    pages = yaml.safe_load((HERE / "report" / "pages.yaml").read_text(encoding="utf-8"))
    problems: list[str] = []
    cols = {(t["name"], c["name"]) for t in spec["tables"] for c in t["columns"]}
    ms = measures()
    for t in spec["tables"]:
        path = export / f"{t['file']}.csv"
        if not path.exists():
            problems.append(f"missing export {path.name}")
            continue
        with path.open(encoding="utf-8") as f:
            header = next(csv.reader(f))
        for c in t["columns"]:
            if c["source"] not in header:
                problems.append(f"{t['name']}.{c['name']}: no column {c['source']} in {path.name}")
    names = {t["name"] for t in spec["tables"]}
    for rel in spec["relationships"]:
        for end in (rel["from"], rel["to"]):
            tbl, col = end.split(".", 1)
            if (tbl, col) not in cols:
                problems.append(f"relationship {end}: unknown column")
    cw, ch = pages["canvas"]["width"], pages["canvas"]["height"]
    for page in pages["pages"]:
        for v in page["visuals"]:
            where = f"{page['id']}/{v['id']}"
            stray = set(v) - KNOWN_KEYS
            if stray:  # a comma inside an unquoted flow-mapping value splits it into stray keys
                problems.append(f"{where}: unknown keys {sorted(stray)} (comma in a title?)")
            x, y, w, h = v["pos"]
            if x < 0 or y < 0 or x + w > cw or y + h > ch:
                problems.append(f"{where}: outside the canvas")
            if v["type"] not in NO_ALT and not v.get("alt"):
                problems.append(f"{where}: no alt text")
            for ref in [*v.get("columns", []), *v.get("tooltip_columns", [])]:
                m = re.fullmatch(r"(\w+)\[(.+)\]", ref)
                if not m or (m.group(1), m.group(2)) not in cols:
                    problems.append(f"{where}: unknown column {ref}")
            used = [*v.get("measures", []), *v.get("tooltip_measures", [])]
            if v.get("order_by"):
                used.append(v["order_by"])
            if v.get("visual_filter"):
                used.append(v["visual_filter"].split("=")[0].strip())
            for name in used:
                if name not in ms:
                    problems.append(f"{where}: unknown measure {name}")
    for t in names:
        if not (HERE / "powerquery" / f"{t}.pq").exists():
            problems.append(f"missing powerquery script for {t}")
    return problems


if __name__ == "__main__":
    found = check()
    print("\n".join(found) if found else "report specification is consistent")
    raise SystemExit(1 if found else 0)
