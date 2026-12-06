"""Generate the PBIR report pages (page.json and visual.json files) from report/pages.yaml.

Called by build_tmdl.py. Every visual in the spec becomes one visual container; fields are
resolved to model tables (measures live in `_Measures`). Nothing is edited by hand.

Behaviors worth knowing (each was found by rendering the pages in Power BI Desktop):
- a card holds one field, so a spec card with several measures becomes a multi-row card;
- line charts start their value axis at zero (brand rule: zero baseline) unless the spec sets
  `zero_baseline: false`; a second column on a line chart becomes its series;
- tables hide the totals row; `top_n` and `visual_filter` in the spec become real visual filters;
- the page with `drill_through` in the spec is a hidden drill-through page bound to that field.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
PAGES = HERE / "report" / "pages.yaml"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
MEASURES_TABLE = "_Measures"

# spec type -> (PBIR visualType, column role, measure role)
TYPES = {
    "card": ("card", "Values", "Values"),
    "lineChart": ("lineChart", "Category", "Y"),
    "stackedColumnChart": ("columnChart", "Category", "Y"),
    "clusteredColumnChart": ("clusteredColumnChart", "Category", "Y"),
    "clusteredBarChart": ("clusteredBarChart", "Category", "Y"),
    "hundredPercentStackedBarChart": ("hundredPercentStackedBarChart", "Category", "Y"),
    "scatterChart": ("scatterChart", "Category", "X/Y"),
    "tableEx": ("tableEx", "Values", "Values"),
    "slicer": ("slicer", "Values", "Values"),
}


# Text cards that sit in a 40 px strip: no title, value only, at this font size.
COMPACT_CARDS = {
    "status": 11,
    "title": 18,
    "a_scenario": 16,
    "a_ratio": 14,
}


def _chrome():
    """Load build_chrome.py by path (works run as a script or imported)."""
    import importlib.util
    import sys

    name = "ff_build_chrome"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, HERE / "build_chrome.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


CHROME_TYPES = ("rect", "image", "rich", "nav")


def _lit(value) -> dict:
    if isinstance(value, bool):
        return {"expr": {"Literal": {"Value": "true" if value else "false"}}}
    if isinstance(value, (int, float)):
        return {"expr": {"Literal": {"Value": f"{value}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(value).replace("'", "''") + "'"}}}


def _col(table: str, col: str) -> dict:
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}}


def _measure(name: str) -> dict:
    return {"Measure": {"Expression": {"SourceRef": {"Entity": MEASURES_TABLE}}, "Property": name}}


def _projection(field: dict, table: str, name: str, active: bool = False) -> dict:
    p = {"field": field, "queryRef": f"{table}.{name}", "nativeQueryRef": name}
    if active:
        p["active"] = True
    return p


def _hash(*parts: str, n: int = 20) -> str:
    return hashlib.sha1("/".join(("flowforge-slp", *parts)).encode()).hexdigest()[:n]


def _split(ref: str) -> tuple[str, str]:
    m = re.fullmatch(r"([\w ]+)\[([^\]]+)\]", ref)
    assert m, ref
    return m.group(1), m.group(2)


def _query(v: dict, kind: str) -> dict:
    _, col_role, meas_role = TYPES[kind]
    state: dict[str, dict] = {}

    def add(role: str, proj: dict) -> None:
        state.setdefault(role, {"projections": []})["projections"].append(proj)

    for i, ref in enumerate(v.get("columns", [])):
        t, c = _split(ref)
        role = col_role
        if kind in (
            "stackedColumnChart",
            "lineChart",
            "scatterChart",
            "hundredPercentStackedBarChart",
        ):
            role = "Category" if i == 0 else "Series"
        add(role, _projection(_col(t, c), t, c, active=kind not in ("tableEx", "slicer")))
    for j, m in enumerate(v.get("measures", [])):
        role = meas_role
        if meas_role == "X/Y":
            role = "X" if j == 0 else "Y"
        add(role, _projection(_measure(m), MEASURES_TABLE, m))
    # Extra fields shown in the hover tooltip only (charts, not tables or cards)
    for ref in v.get("tooltip_columns", []):
        t, c = _split(ref)
        add("Tooltips", _projection(_col(t, c), t, c))
    for m in v.get("tooltip_measures", []):
        add("Tooltips", _projection(_measure(m), MEASURES_TABLE, m))
    q: dict = {"queryState": state}
    if v.get("order_by"):
        q["sortDefinition"] = {
            "sort": [{"field": _measure(v["order_by"]), "direction": "Descending"}],
            "isDefaultSort": True,
        }
    elif v.get("sort_column"):  # P4: keep a time axis in order (e.g. forecast quarters)
        t, c = _split(v["sort_column"])
        q["sortDefinition"] = {
            "sort": [{"field": _col(t, c), "direction": "Ascending"}],
            "isDefaultSort": True,
        }
    return q


def _topn_filter(page: str, v: dict) -> dict:
    """Keep the top N values of the visual's first column, ranked by a measure."""
    table, col = _split(v["columns"][0])
    by = v.get("order_by") or v["measures"][0]
    return {
        "name": _hash(page, v["id"], "topn", n=16),
        "field": _col(table, col),
        "type": "TopN",
        "filter": {
            "Version": 2,
            "From": [
                {"Name": "s", "Entity": table, "Type": 0},
                {
                    "Name": "s1",
                    "Expression": {
                        "Subquery": {
                            "Query": {
                                "Version": 2,
                                "From": [
                                    {"Name": "s2", "Entity": table, "Type": 0},
                                    {"Name": "m", "Entity": MEASURES_TABLE, "Type": 0},
                                ],
                                "Select": [
                                    {
                                        "Column": {
                                            "Expression": {"SourceRef": {"Source": "s2"}},
                                            "Property": col,
                                        },
                                        "Name": "field",
                                    }
                                ],
                                "OrderBy": [
                                    {
                                        "Direction": 2,
                                        "Expression": {
                                            "Measure": {
                                                "Expression": {"SourceRef": {"Source": "m"}},
                                                "Property": by,
                                            }
                                        },
                                    }
                                ],
                                "Top": int(v["top_n"]),
                            }
                        }
                    },
                    "Type": 2,
                },
            ],
            "Where": [
                {
                    "Condition": {
                        "In": {
                            "Expressions": [
                                {
                                    "Column": {
                                        "Expression": {"SourceRef": {"Source": "s"}},
                                        "Property": col,
                                    }
                                }
                            ],
                            "Table": {"SourceRef": {"Source": "s1"}},
                        }
                    }
                }
            ],
        },
        "howCreated": "User",
    }


def _not_blank_filter(page: str, v: dict) -> dict:
    """Exclude the blank member of the visual's first column ('is not blank')."""
    table, col = _split(v["columns"][0])
    return {
        "name": _hash(page, v["id"], "notblank", n=16),
        "field": _col(table, col),
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "d", "Entity": table, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "Not": {
                            "Expression": {
                                "In": {
                                    "Expressions": [
                                        {
                                            "Column": {
                                                "Expression": {"SourceRef": {"Source": "d"}},
                                                "Property": col,
                                            }
                                        }
                                    ],
                                    "Values": [[{"Literal": {"Value": "null"}}]],
                                }
                            }
                        }
                    }
                }
            ],
        },
        "howCreated": "User",
    }


def _measure_equals_filter(page: str, v: dict) -> dict:
    """Visual filter 'measure = value' from spec text such as 'Current DD Flag = 0'."""
    name, value = [s.strip() for s in v["visual_filter"].split("=")]
    return {
        "name": _hash(page, v["id"], "measure", n=16),
        "field": _measure(name),
        "type": "Advanced",
        "filter": {
            "Version": 2,
            "From": [{"Name": "m", "Entity": MEASURES_TABLE, "Type": 0}],
            "Where": [
                {
                    "Condition": {
                        "Comparison": {
                            "ComparisonKind": 0,
                            "Left": {
                                "Measure": {
                                    "Expression": {"SourceRef": {"Source": "m"}},
                                    "Property": name,
                                }
                            },
                            "Right": {"Literal": {"Value": f"{value}L"}},
                        }
                    }
                }
            ],
        },
        "howCreated": "User",
    }


def _textbox(v: dict, footer: str) -> dict:
    text = footer if v["text"] == "footer" else v["text"]
    paras = []
    if v.get("heading"):
        paras.append(
            {
                "textRuns": [
                    {
                        "value": v["heading"],
                        "textStyle": {
                            "fontSize": v.get("heading_size", "16pt"),
                            "fontWeight": "bold",
                            **(
                                {"fontFamily": _chrome().SERIF, "color": _chrome().FOREST}
                                if v.get("serif")
                                else {}
                            ),
                        },
                    }
                ]
            }
        )
        paras.append({"textRuns": [{"value": " ", "textStyle": {"fontSize": "6pt"}}]})
    # 9 pt footer: at 10 pt Desktop clipped its descenders in the 24 px strip
    size = v.get("size") or {"footer": "9pt", "title": "18pt"}.get(v["id"], "12pt")
    weight = "normal"
    style_extra = {}
    if v["id"] == "title":  # sits on the dark header band
        ch = _chrome()
        style_extra = {"fontFamily": ch.SERIF, "color": ch.IVORY}
    elif v.get("serif_body"):
        style_extra = {"fontFamily": _chrome().SERIF, "color": _chrome().FOREST}
        weight = "bold"
    elif v.get("muted"):
        style_extra = {"color": _chrome().MUTED}
    for line in text.split("\n"):
        paras.append(
            {
                "textRuns": [
                    {
                        "value": line,
                        "textStyle": {"fontSize": size, "fontWeight": weight, **style_extra},
                    }
                ]
            }
        )
        if v.get("heading") and not v.get("tight"):
            paras.append({"textRuns": [{"value": " ", "textStyle": {"fontSize": "6pt"}}]})
    is_title = v["id"] == "title"
    background = {"show": _lit(False)}
    if is_title:  # the title text box is the full-width Deep Forest header band
        for p in paras:
            p["horizontalTextAlignment"] = "center"
        background = {
            "show": _lit(True),
            "color": {"solid": {"color": _lit(_chrome().FOREST)}},
            "transparency": _lit(0),
        }
    return {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": paras}}]},
        "visualContainerObjects": {
            "background": [{"properties": background}],
            "border": [{"properties": {"show": _lit(False)}}],
            "visualHeader": [{"properties": {"show": _lit(False)}}],
            "title": [{"properties": {"show": _lit(False)}}],  # no empty title row on text boxes
        },
    }


def visual_json(
    page_id: str, v: dict, z: int, footer: str, n_visuals: int, page_ids: dict | None = None
) -> dict:
    x, y, w, h = v["pos"]
    base: dict = {
        "$schema": f"{SCHEMA}/visualContainer/2.0.0/schema.json",
        "name": _hash(page_id, v["id"]),
        # Desktop's Tab order list runs from the HIGHEST tabOrder down (checked in Desktop 2.159:
        # tabOrder = z listed the footer first and the title last), so the first visual in the
        # spec gets the highest value and the keyboard follows the spec order.
        "position": {
            "x": x,
            "y": y,
            # layer: spec order, except a visual marked `below` (the Home cover image) sits under
            # everything so the header band overlaps its edge
            "z": 0 if v.get("below") else z + 1,
            "height": h,
            "width": w,
            "tabOrder": n_visuals - z,
        },
    }
    if v["type"] == "textbox":
        base["visual"] = _textbox(v, footer)
        return base
    if v["type"] in CHROME_TYPES:
        base["visual"] = _chrome().visual(v, page_ids or {})
        return base

    kind = v["type"]
    vtype = TYPES[kind][0]
    measures = v.get("measures", [])
    if kind == "card" and len(measures) > 1:
        vtype = "multiRowCard"  # a plain card cannot hold two fields
    container: dict = {}
    objects: dict = {}
    if kind in ("card", "slicer"):
        # The hover header (focus mode, export icons) of a card overlapped the slicer above it and
        # intercepted clicks on the slicer dropdown in Desktop. Cards and slicers do not need it.
        container["visualHeader"] = [{"properties": {"show": _lit(False)}}]
    show_title = bool(v.get("title")) and v["id"] not in COMPACT_CARDS
    if v.get("title"):
        text = _lit(v["title"])
        if v.get("title_measure"):  # title driven by a measure (e.g. value plus change)
            text = {"expr": {"Measure": _measure(v["title_measure"])["Measure"]}}
        props = {"show": _lit(show_title), "text": text}
        if kind == "slicer":
            props["fontSize"] = _lit(10)
        container["title"] = [{"properties": props}]
    if v.get("alt"):
        container["general"] = [{"properties": {"altText": _lit(v["alt"])}}]
    if kind == "clusteredBarChart":
        # tighter padding: with Desktop's 20 px minimum bar height the default padding cost
        # the eighth bar in a 204 px visual
        container["padding"] = [
            {
                "properties": {
                    "top": _lit(2),
                    "bottom": _lit(0),
                    "left": _lit(8),
                    "right": _lit(8),
                }
            }
        ]
    if kind == "card":
        if vtype == "card":  # a multi-row card needs its row labels
            objects["categoryLabels"] = [{"properties": {"show": _lit(False)}}]
        if v["id"] in COMPACT_CARDS:  # one-line text cards: value only, small font
            objects["labels"] = [{"properties": {"fontSize": _lit(COMPACT_CARDS[v["id"]])}}]
    if kind == "slicer":
        objects["header"] = [{"properties": {"show": _lit(False)}}]  # the container title names it
        # a what-if weight is a single-value slider; every other slicer is a dropdown
        mode = "Single" if v.get("mode") == "slider" else "Dropdown"
        objects["data"] = [{"properties": {"mode": _lit(mode)}}]
        if v.get("default") is not None:
            # start the slider on the pipeline weight, in the form Desktop saves a single-value
            # numeric slicer (numericStart plus an equality filter; checked in Desktop 2.159)
            t, c = _split(v["columns"][0])
            lit = {"Literal": {"Value": f"{v['default']}D"}}
            objects["data"][0]["properties"]["numericStart"] = {"expr": lit}
            objects["general"] = [
                {
                    "properties": {
                        "filter": {
                            "filter": {
                                "Version": 2,
                                "From": [{"Name": "d", "Entity": t, "Type": 0}],
                                "Where": [
                                    {
                                        "Condition": {
                                            "Comparison": {
                                                "ComparisonKind": 0,
                                                "Left": {
                                                    "Column": {
                                                        "Expression": {
                                                            "SourceRef": {"Source": "d"}
                                                        },
                                                        "Property": c,
                                                    }
                                                },
                                                "Right": lit,
                                            }
                                        }
                                    }
                                ],
                            }
                        }
                    }
                }
            ]
    if kind == "slicer" and v.get("mode") == "slider":
        # weight sliders sit on one shared panel: no own card, a forest track and handle, the value
        # in a compact mono box, the label in forest
        ch = _chrome()
        container["background"] = [{"properties": {"show": _lit(False)}}]
        container["border"] = [{"properties": {"show": _lit(False)}}]
        container["dropShadow"] = [{"properties": {"show": _lit(False)}}]
        container["padding"] = [
            {"properties": {"top": _lit(0), "bottom": _lit(0), "left": _lit(4), "right": _lit(8)}}
        ]
        container["title"][0]["properties"].update(
            {
                "fontColor": {"solid": {"color": _lit(ch.FOREST)}},
                "bold": _lit(True),
                "fontFamily": _lit(ch.SANS),
            }
        )
        objects["slider"] = [
            {
                "properties": {
                    "show": _lit(True),
                    # property names as Desktop saves them: color = handle border and selected
                    # range, handleFillColor = handle, secondaryLineColor = rest of the track
                    "color": {"solid": {"color": _lit(ch.FOREST_HOVER)}},
                    "handleFillColor": {"solid": {"color": _lit(ch.FOREST_HOVER)}},
                    "secondaryLineColor": {"solid": {"color": _lit(ch.SAGE_LIGHT)}},
                }
            }
        ]
        objects["numericInputStyle"] = [
            {
                "properties": {
                    "fontColor": {"solid": {"color": _lit(ch.FOREST)}},
                    "background": {"solid": {"color": _lit(ch.SAGE_ALT)}},
                    "fontFamily": _lit(ch.MONO),
                    "textSize": _lit(10),
                }
            }
        ]
    sync = None
    if kind == "slicer":
        # the same field on different pages is one synced slicer, so a Month or Criticality choice
        # carries to every page (Month sets the as-of date; it must not silently reset per page)
        sync = {
            "groupName": v["columns"][0].replace("[", ".").rstrip("]"),
            "fieldChanges": True,
            "filterChanges": True,
        }
    if kind == "scatterChart" and v.get("color_measure"):
        # marker colour from a measure that returns a hex code (one colour per action group,
        # recomputed with the weight sliders); a legend cannot take a measure, so the title names
        # the colours
        objects["dataPoint"] = [
            {
                "properties": {
                    "fill": {"solid": {"color": {"expr": _measure(v["color_measure"])}}}
                },
                "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]},
            }
        ]
    if kind == "scatterChart":  # name every point with its category (the scenario id)
        objects["categoryLabels"] = [{"properties": {"show": _lit(True), "fontSize": _lit(9)}}]
    if kind == "hundredPercentStackedBarChart":
        objects["categoryAxis"] = [
            {"properties": {"showAxisTitle": _lit(False), "fontSize": _lit(9)}}
        ]
        objects["valueAxis"] = [{"properties": {"show": _lit(False)}}]
        objects["legend"] = [{"properties": {"showTitle": _lit(False), "position": _lit("Top")}}]
        objects["labels"] = [{"properties": {"show": _lit(True), "fontSize": _lit(10)}}]
    if kind == "lineChart" and v.get("zero_baseline", True):
        objects["valueAxis"] = [{"properties": {"start": _lit(0)}}]
    if kind == "tableEx":
        ch = _chrome()
        objects["total"] = [{"properties": {"totals": _lit(False)}}]
        # alternating rows: Ivory 2 (paper) and a light sage; headers in Deep Forest
        objects["values"] = [
            {
                "properties": {
                    "fontColor": {"solid": {"color": _lit(ch.INK)}},
                    "backColorPrimary": {"solid": {"color": _lit(ch.PAPER)}},
                    "backColorSecondary": {"solid": {"color": _lit(ch.SAGE_ALT)}},
                    "fontFamily": _lit(ch.SANS),
                }
            }
        ]
        objects["columnHeaders"] = [
            {
                "properties": {
                    "fontColor": {"solid": {"color": _lit(ch.FOREST)}},
                    "backColor": {"solid": {"color": _lit(ch.PAPER)}},
                    "fontFamily": _lit(ch.SANS),
                    "bold": _lit(True),
                }
            }
        ]
        objects["grid"] = [
            {
                "properties": {
                    "gridVertical": _lit(False),
                    "gridHorizontal": _lit(True),
                    "gridHorizontalColor": {"solid": {"color": _lit(ch.BORDER)}},
                }
            }
        ]
    if kind in ("lineChart", "stackedColumnChart", "clusteredColumnChart", "clusteredBarChart"):
        # the chart title names the measure and the category, so axis and legend titles only
        # take space (checked in Desktop: they truncated labels and forced scroll bars)
        cat = {"showAxisTitle": _lit(False)}
        if v["columns"][0] == "Date[Month]" or kind == "clusteredBarChart":
            # smaller labels: Desktop picks readable date ticks, and bar charts fit 8-10 bars
            # without a scroll bar
            cat["fontSize"] = _lit(9)
        if kind == "clusteredBarChart":
            # Desktop's minimum bar height is 20 px, so 8 bars only fit without a scroll bar
            # once the value axis is gone; data labels on the bars carry the values instead
            cat["preferredCategoryWidth"] = _lit(20)
            cat["innerPadding"] = _lit(20)
            cat["maxMarginFactor"] = _lit(40)  # room for "Harness instrument panel"
        objects["categoryAxis"] = [{"properties": cat}]
        value = objects.setdefault("valueAxis", [{"properties": {}}])[0]["properties"]
        value["showAxisTitle"] = _lit(False)
        if len(v["columns"]) > 1:
            objects["legend"] = [{"properties": {"showTitle": _lit(False)}}]
        if kind in ("clusteredBarChart", "stackedColumnChart", "clusteredColumnChart"):
            # direct data labels instead of a value axis (P4: column charts too)
            value["show"] = _lit(False)
            objects["labels"] = [{"properties": {"show": _lit(True), "fontSize": _lit(9)}}]
    visual: dict = {
        "visualType": vtype,
        "query": _query(v, kind),
        "drillFilterOtherVisuals": True,
    }
    if sync:
        visual["syncGroup"] = sync
    if objects:
        visual["objects"] = objects
    if container:
        visual["visualContainerObjects"] = container
    base["visual"] = visual
    filters = []
    if kind == "slicer" and v["columns"][0].startswith("Date["):
        filters.append(_not_blank_filter(page_id, v))  # defensive: hide a blank member
    if v.get("top_n"):
        filters.append(_topn_filter(page_id, v))
    if v.get("visual_filter"):
        filters.append(_measure_equals_filter(page_id, v))
    if filters:
        base["filterConfig"] = {"filters": filters}
    return base


def _drillthrough(page_id: str, field_ref: str) -> dict:
    """Drill-through page settings, in the exact shape Power BI Desktop writes itself.

    (A first hand-written version made Desktop fail to load the report; this one was copied
    from a page configured in the Desktop UI and saved.) 'Keep all filters' is Desktop's
    default, so the date slicer selection carries over to the detail page.
    """
    table, col = _split(field_ref)
    fname = _hash(page_id, "drill", n=20)
    return {
        "$schema": f"{SCHEMA}/page/2.1.0/schema.json",
        "filterConfig": {
            "filters": [
                {
                    "name": fname,
                    "field": _col(table, col),
                    "type": "Categorical",
                    "howCreated": "Drillthrough",
                }
            ]
        },
        "pageBinding": {
            "name": _hash(page_id, "binding", n=20),
            "type": "Drillthrough",
            "parameters": [
                {
                    "name": _hash(page_id, "param", n=20),
                    "boundFilter": fname,
                    "asAggregation": False,
                    "qnaSingleSelectRequired": False,
                    "fieldExpr": _col(table, col),
                }
            ],
        },
        "type": "Drillthrough",
        "visibility": "HiddenInViewMode",  # reached by right-click > Drill through, not by tab
    }


def page_files(report_def: Path) -> dict[Path, str]:
    """Return {path: text} for pages.json, each page.json and every visual.json."""
    spec = yaml.safe_load(PAGES.read_text(encoding="utf-8"))
    footer = spec["footer_text"]
    canvas = spec["canvas"]
    files: dict[Path, str] = {}
    ch = _chrome()
    spec["pages"] = [ch.home_page(), *spec["pages"]]  # Home is the first page and the entry point
    for page in spec["pages"]:
        if page.get("chrome", True):
            own = list(page["visuals"])
            title = [v for v in own if v["id"] == "title"]
            status = [v for v in own if v["id"] == "status"]
            rest = [v for v in own if v["id"] not in ("title", "status")]
            head = ch.header(page["id"])
            page["visuals"] = title + head + status + rest
    order = [p["id"] for p in spec["pages"]]
    page_ids = {pid: pid for pid in order}
    pages_dir = report_def / "pages"
    files[pages_dir / "pages.json"] = (
        json.dumps(
            {
                "$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                "pageOrder": order,
                "activePageName": order[0],
            },
            indent=2,
        )
        + "\n"
    )
    for page in spec["pages"]:
        pdir = pages_dir / page["id"]
        pj = {
            "$schema": f"{SCHEMA}/page/2.1.0/schema.json",
            "name": page["id"],
            "displayName": page["title"],
            "displayOption": "FitToPage",
            "height": canvas["height"],
            "width": canvas["width"],
            # top-aligned canvas: the title band sits flush with the top edge of the view
            # instead of floating with a gap above it
            "objects": {
                "displayArea": [
                    {"properties": {"verticalAlignment": {"expr": {"Literal": {"Value": "'Top'"}}}}}
                ]
            },
        }
        if page.get("drill_through"):
            pj.update(_drillthrough(page["id"], page["drill_through"]["field"]))
        files[pdir / "page.json"] = json.dumps(pj, indent=2) + "\n"
        for z, v in enumerate(page["visuals"]):
            vj = visual_json(page["id"], v, z, footer, len(page["visuals"]), page_ids)
            files[pdir / "visuals" / vj["name"] / "visual.json"] = json.dumps(vj, indent=2) + "\n"
    return files
