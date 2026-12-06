"""Generate the FlowForge SLP Power BI project (PBIP) from the specification.

    python dashboards/powerbi/build_tmdl.py                      # placeholder DataRoot
    python dashboards/powerbi/build_tmdl.py --data-root <dir> --out <dir>

Inputs: model/model_spec.yaml, dax/measures.dax, the generated powerquery/*.pq and the theme.
Output: FlowForgeSLP.pbip, FlowForgeSLP.SemanticModel (TMDL) and FlowForgeSLP.Report (pages from
report/pages.yaml, brand theme registered). Nothing is edited by hand. The default output, pbip/,
is git-ignored: the repository links the published report instead of distributing the file.
Copied from the SDL standard layout (powerbi-standard-layout); project names changed only.
"""

from __future__ import annotations

import argparse
import re
import uuid
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SPEC = HERE / "model" / "model_spec.yaml"
DAX = HERE / "dax" / "measures.dax"
PQ = HERE / "powerquery"
DEFAULT_OUT = HERE / "pbip"
NAME = "FlowForgeSLP"
PLACEHOLDER_ROOT = "<REPO>\\dashboards\\exports\\ff-slp-002"

DATA_TYPES = {
    "int": "int64",
    "decimal": "double",
    "text": "string",
    "date": "dateTime",
    "bool": "boolean",
}
FORMATS = {"int": "0", "date": "yyyy-mm-dd"}
T = "\t"


def q(name: str) -> str:
    """Quote a TMDL object name when it has anything beyond letters, digits and underscore."""
    return f"'{name}'" if not re.fullmatch(r"[A-Za-z_]\w*", name) else name


def guid(*parts: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "flowforge-slp/" + "/".join(parts)))


def parse_measures() -> list[dict]:
    text = DAX.read_text(encoding="utf-8")
    parts = re.split(r"^// MEASURE \|(.*)$", text, flags=re.M)
    out = []
    for header, body in zip(parts[1::2], parts[2::2], strict=True):
        meta = {}
        for chunk in header.split(" | "):
            if ":" in chunk:
                k, v = chunk.split(":", 1)
                meta[k.strip()] = v.strip()
        lines = [ln for ln in body.splitlines() if not ln.strip().startswith("//")]
        code = "\n".join(lines).strip()
        first, _, rest = code.partition("\n")
        assert first.strip() == f"{meta['name']} =", f"unexpected measure body start: {first!r}"
        out.append({**meta, "expression": rest.strip("\n")})
    return out


def m_expression(table: str, data_root_param: str = "DataRoot") -> str:
    text = (PQ / f"{table}.pq").read_text(encoding="utf-8")
    return "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("//")).strip()


def _indent_block(text: str, level: int) -> str:
    return "\n".join((T * level + ln) if ln.strip() else "" for ln in text.splitlines())


def column_block(c: dict, table: dict) -> str:
    lines = [f"{T}column {q(c['name'])}", f"{T * 2}dataType: {DATA_TYPES[c['type']]}"]
    if c.get("hidden"):
        lines.append(f"{T * 2}isHidden")
    if table.get("mark_as_date_table") == c["name"]:
        lines.append(f"{T * 2}isKey")
    if c.get("format"):
        lines.append(f"{T * 2}formatString: {c['format']}")
    elif c["type"] in FORMATS:
        lines.append(f"{T * 2}formatString: {FORMATS[c['type']]}")
    lines += [f"{T * 2}summarizeBy: none", f"{T * 2}sourceColumn: {c['name']}"]
    if c.get("sort_by"):
        lines.append(f"{T * 2}sortByColumn: {q(c['sort_by'])}")
    return "\n".join(lines)


def table_file(t: dict, measures: list[dict] | None = None) -> str:
    out = [f"table {q(t['name'])}"]
    if t.get("mark_as_date_table"):
        out.append(f"{T}dataCategory: Time")
    out.append("")
    cols = t["columns"]
    for c in cols:
        out += [column_block(c, t), ""]
    for m in measures or []:
        out.append(measure_block(m))
        out.append("")
    for h in SPEC_DATA["hierarchies"]:
        if h["table"] == t["name"]:
            out.append(f"{T}hierarchy {q(h['name'])}")
            for lvl in h["levels"]:
                out += [f"{T * 2}level {q(lvl)}", f"{T * 3}column: {q(lvl)}"]
            out.append("")
    out += [f"{T}partition {q(t['name'])} = m", f"{T * 2}mode: import", f"{T * 2}source ="]
    out.append(_indent_block(m_expression(t["name"]), 4))
    return "\n".join(out) + "\n"


def measure_block(m: dict) -> str:
    lines = [f"{T}measure {q(m['name'])} = ```", _indent_block(m["expression"], 3), f"{T * 3}```"]
    fmt = m.get("format")
    if fmt and fmt != "@":
        lines.append(f"{T * 2}formatString: {fmt}")
    lines.append(f"{T * 2}displayFolder: {m['folder']}")
    if m.get("hidden") == "true":
        lines.append(f"{T * 2}isHidden")
    return "\n".join(lines)


def measures_table(measures: list[dict], name: str) -> str:
    out = [
        f"table {q(name)}",
        "",
        f"{T}column Placeholder",
        f"{T * 2}dataType: int64",
        f"{T * 2}isHidden",
    ]
    out += [f"{T * 2}summarizeBy: none", f"{T * 2}sourceColumn: Placeholder", ""]
    for m in measures:
        out += [measure_block(m), ""]
    out += [f"{T}partition {q(name)} = m", f"{T * 2}mode: import", f"{T * 2}source ="]
    out.append(_indent_block("#table(type table [Placeholder = Int64.Type], {{0}})", 4))
    return "\n".join(out) + "\n"


def parameter_file(p: dict) -> str:
    """What-if parameter: a calculated table GENERATESERIES(0, 100, 5) flagged as a parameter, so
    Desktop offers it as a single-value slider. The measure that reads it lives in measures.dax."""
    n = q(p["name"])
    return "\n".join(
        [
            f"table {n}",
            f"{T}lineageTag: {guid('param', p['name'])}",
            "",
            f"{T}column {n}",
            f"{T * 2}dataType: int64",
            f"{T * 2}formatString: 0",
            f"{T * 2}lineageTag: {guid('param', p['name'], 'col')}",
            f"{T * 2}summarizeBy: none",
            f"{T * 2}sourceColumn: [Value]",
            "",
            f"{T * 2}extendedProperty ParameterMetadata =",
            f"{T * 4}{{",
            f'{T * 4}  "version": 0',
            f"{T * 4}}}",
            "",
            f"{T}partition {n} = calculated",
            f"{T * 2}mode: import",
            f"{T * 2}source = GENERATESERIES(0, 100, 5)",
            "",
        ]
    )


def relationships_file(rels: list[dict]) -> str:
    out = []
    for r in rels:
        ft, fc = r["from"].split(".", 1)
        tt, tc = r["to"].split(".", 1)
        out.append(f"relationship {guid(r['from'], r['to'])}")
        if not r.get("active", True):
            out.append(f"{T}isActive: false")
        out += [f"{T}fromColumn: {q(ft)}.{q(fc)}", f"{T}toColumn: {q(tt)}.{q(tc)}", ""]
    return "\n".join(out)


def model_file(spec: dict, table_names: list[str]) -> str:
    m = spec["model"]
    out = [
        "model Model",
        f"{T}culture: {m['culture']}",
        f"{T}defaultPowerBIDataSourceVersion: powerBI_V3",
        f"{T}discourageImplicitMeasures",
        f"{T}sourceQueryCulture: {m['culture']}",
        "",
    ]
    out += [f"ref table {q(n)}" for n in table_names]
    out += ["", f"ref expression {m['data_root_parameter']}", ""]
    return "\n".join(out)


def expressions_file(param: str, data_root: str) -> str:
    escaped = data_root.replace('"', '""')
    return (
        f'expression {param} = "{escaped}" meta '
        '[IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]\n'
    )


SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
THEME_FILE = "flowforge-theme.json"
VERSIONS = {"visual": "1.8.50", "report": "2.0.50", "page": "1.3.50"}


def _json(obj: dict) -> str:
    import json

    return json.dumps(obj, indent=2) + "\n"


def report_files(project: Path) -> dict[Path, str | bytes]:
    """PBIP wrapper: one blank page and the brand theme registered, ready to open in Desktop."""
    rep = project / f"{NAME}.Report"
    d = rep / "definition"
    theme = (HERE / "themes" / THEME_FILE).read_text(encoding="utf-8")
    images = _pages_module()._chrome().resources()
    return {
        project / f"{NAME}.pbip": _json(
            {
                "version": "1.0",
                "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                "settings": {"enableAutoRecovery": True},
            }
        ),
        rep / "definition.pbir": _json(
            {
                "version": "4.0",
                "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}},
            }
        ),
        d / "version.json": _json(
            {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}
        ),
        d / "report.json": _json(
            {
                "$schema": f"{SCHEMA}/report/3.0.0/schema.json",
                "themeCollection": {
                    "baseTheme": {
                        "name": "CY24SU10",
                        "reportVersionAtImport": VERSIONS,
                        "type": "SharedResources",
                    },
                    "customTheme": {
                        "name": THEME_FILE,
                        "reportVersionAtImport": VERSIONS,
                        "type": "RegisteredResources",
                    },
                },
                "resourcePackages": [
                    {
                        "name": "RegisteredResources",
                        "type": "RegisteredResources",
                        "items": [
                            {"name": THEME_FILE, "path": THEME_FILE, "type": "CustomTheme"},
                            *[{"name": n, "path": n, "type": "Image"} for n in sorted(images)],
                        ],
                    }
                ],
            }
        ),
        **_pages_module().page_files(d),
        rep / "StaticResources" / "RegisteredResources" / THEME_FILE: theme,
        **{rep / "StaticResources" / "RegisteredResources" / n: t for n, t in images.items()},
    }


def _pages_module():
    """Load build_pages.py by path so this works whether run as a script or imported."""
    import importlib.util
    import sys

    name = "ff_build_pages"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, HERE / "build_pages.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def build(project: Path, data_root: str) -> list[Path]:
    global SPEC_DATA
    SPEC_DATA = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    measures = parse_measures()
    mt = SPEC_DATA["model"]["measures_table"]
    params = SPEC_DATA.get("parameters", [])
    names = [t["name"] for t in SPEC_DATA["tables"]] + [p["name"] for p in params] + [mt]
    out = project / f"{NAME}.SemanticModel"
    defn = out / "definition"
    (defn / "tables").mkdir(parents=True, exist_ok=True)
    files: dict[Path, str | bytes] = {
        **report_files(project),
        out / "definition.pbism": '{\n  "version": "4.2",\n  "settings": {}\n}\n',
        defn / "database.tmdl": "database FlowForge_SLP\n\tcompatibilityLevel: 1600\n",
        defn / "model.tmdl": model_file(SPEC_DATA, names),
        defn / "expressions.tmdl": expressions_file(
            SPEC_DATA["model"]["data_root_parameter"], data_root
        ),
        defn / "relationships.tmdl": relationships_file(SPEC_DATA["relationships"]),
        defn / "tables" / f"{mt}.tmdl": measures_table(measures, mt),
    }
    for t in SPEC_DATA["tables"]:
        files[defn / "tables" / f"{t['name']}.tmdl"] = table_file(t)
    for p in params:
        files[defn / "tables" / f"{p['name']}.tmdl"] = parameter_file(p)
    keep = set(files)
    for root in (project / f"{NAME}.Report" / "definition", defn):  # drop stale generated files
        for old in sorted(root.rglob("*"), reverse=True) if root.exists() else []:
            if old.is_file() and old not in keep:
                old.unlink()
            elif old.is_dir() and not any(old.iterdir()):
                old.rmdir()
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):  # registered images (PNG)
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
    return list(files)


SPEC_DATA: dict = {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--data-root", default=PLACEHOLDER_ROOT)
    args = ap.parse_args()
    written = build(args.out, args.data_root)
    print(f"wrote {len(written)} files to {args.out}")


if __name__ == "__main__":
    main()
