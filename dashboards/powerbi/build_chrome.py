"""Report chrome for FlowForge SLP: header, navigation row, Home page and the line icons they use.

Imported by build_pages.py (page layout) and build_tmdl.py (registered resources). Copied from
the SDL standard layout (powerbi-standard-layout) with the FlowForge pages, texts and Home content.

Colors are looked up in dashboards/powerbi/tokens.json; none is typed here. The logo is the
author's own vector (assets/brand/sa-monogram-c2-forest.svg, used as is); on the dark header only
its forest fill is swapped for the ivory token. Icons are simple 24 px line icons. The Home page
opens with the author cover picture (build_cover.py) or, until supplied, a Deep Forest panel.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "exports" / "ff-slp-002"
T = json.loads((HERE / "tokens.json").read_text(encoding="utf-8"))["light"]

FOREST, FOREST_HOVER = T["sa-forest-900"], T["sa-forest-700"]
IVORY, PAPER, WHITE = T["sa-ivory"], T["sa-paper"], T["sa-white"]
SAGE_LIGHT, SAGE, SAGE_ALT = T["sa-sage-200"], T["sa-sage-500"], T["sa-sage-100"]
BORDER, INK, MUTED = T["sa-gray-200"], T["sa-near-black"], T["sa-gray-600"]
SERIF, SANS, MONO = "Newsreader", "IBM Plex Sans", "IBM Plex Mono"
SCHEMA_VISUAL = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"

LOGO_SRC = HERE / "assets" / "brand" / "sa-monogram-c2-forest.svg"
HERO_SRC = HERE / "assets" / "brand" / "home-hero.jpg"  # built by build_cover.py
LOGO_FOREST_FILL = "#0B302B"  # the fill inside the official SVG that is swapped on dark backgrounds
TITLE = "FlowForge SLP"

NAV = [  # (page id, label)
    ("exec", "Executive Overview"),
    ("flow", "Material Flow"),
    ("layout", "Layout Performance"),
    ("sim", "Simulation Results"),
    ("fin", "Financial Impact"),
    ("meth", "Methodology & Data"),
]

ICONS = {
    "home": "M3 11l9-8 9 8M5 10v10h14V10M10 20v-6h4v6",
    "chart": "M4 20V10M10 20V4M16 20v-8M22 20H2",
    "grid": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    "docsearch": "M6 3h8l4 4v5M6 3v18h6M14 3v4h4M17 20a3 3 0 100-6 3 3 0 000 6M19.2 18.2L22 21",
    "shield": "M12 3l8 3v6c0 4.5-3.3 7.8-8 9-4.7-1.2-8-4.5-8-9V6zM8.5 12l2.5 2.5 4.5-5",
    "info": "M12 21a9 9 0 100-18 9 9 0 000 18M12 11v5M12 8v.1",
    "calendar": "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
    "layers": "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
}
ICON_COLORS = {"ivory": IVORY, "forest": FOREST, "sage": SAGE_LIGHT}


def icon_svg(name: str, color: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="{ICONS[name]}"/></svg>\n'
    )


def resources() -> dict[str, str | bytes]:
    """Registered image resources: {file name: svg text}."""
    logo = LOGO_SRC.read_text(encoding="utf-8")
    assert LOGO_FOREST_FILL in logo
    files: dict[str, str | bytes] = {
        "sa-monogram-ivory.svg": logo.replace(LOGO_FOREST_FILL, IVORY),
        "sa-monogram-forest.svg": logo,
    }
    for name in ICONS:
        for cname, color in ICON_COLORS.items():
            files[f"icon-{name}-{cname}.svg"] = icon_svg(name, color)
    if HERO_SRC.exists():
        files["home-hero.jpg"] = HERO_SRC.read_bytes()
    return files


# ---------------------------------------------------------------------------------- spec helpers
def _lit(v) -> dict:
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}


def _fill(color: str) -> dict:
    return {"solid": {"color": _lit(color)}}


def _spec(vid: str, kind: str, pos: list[int], **kw) -> dict:
    return {"id": vid, "type": kind, "pos": pos, **kw}


def header(page_id: str) -> list[dict]:
    """Header band, logo, wordmark, Home button and the navigation row for one page."""
    v = [
        _spec(
            "c_logo",
            "image",
            [20, 4, 48, 48],
            res="sa-monogram-ivory.svg",
            alt="Stephany Alves monogram",
        ),
        _spec(
            "c_wordmark",
            "rich",
            [76, 4, 244, 48],
            paras=[
                [("Stephany Alves", {"fontFamily": SERIF, "fontSize": "13pt", "color": IVORY})],
                [
                    (
                        "SIGNAL & STRUCTURE",
                        {"fontFamily": SANS, "fontSize": "7pt", "color": SAGE_LIGHT},
                    )
                ],
            ],
        ),
        _spec(
            "c_home",
            "nav",
            [1136, 12, 124, 32],
            target="home",
            label="Home",
            style="header",
            alt="Go to the Home page",
        ),
    ]
    for i, (target, label) in enumerate(NAV):
        v.append(
            _spec(
                f"c_nav_{target}",
                "nav",
                [20 + i * 156, 58, 150, 30],
                target=target,
                label=label,
                style="tab_on" if target == page_id else "tab",
                alt=f"Go to {label}",
            )
        )
    return v


def meta() -> dict:
    """Coverage of the study, read from the exported CSVs."""
    with (DATA / "meta.csv").open(encoding="utf-8") as f:
        row = next(csv.DictReader(f))
    with (DATA / "dim_scenario.csv").open(encoding="utf-8") as f:
        scenarios = sum(1 for _ in csv.DictReader(f))
    return {
        "dataset": row["dataset_id"],
        "reps": row["replications"],
        "scenarios": str(scenarios),
        "selected": row["selected_s3"] or "none",
    }


def _t(text: str, family: str, size: str, color: str, weight: str | None = None) -> tuple:
    st = {"fontFamily": family, "fontSize": size, "color": color}
    if weight:
        st["fontWeight"] = weight
    return (text, st)


# The cover names the three steps of the study across the band; with a picture they sit on its
# strip, without one they sit on a Deep Forest panel.
STAGES = [  # (label, x, width)
    ("Plan  ·  flows and relationships (SLP)", 20, 440),
    ("Optimize  ·  CP-SAT and CRAFT layouts", 470, 400),
    ("Simulate  ·  SimPy with confidence intervals", 880, 380),
]
HOME_KPIS = [  # (card title, measure, alt text)
    (
        "Selected layout cost per day",
        "Focus Cost per Day",
        "Planned handling cost per day of the selected S3 point",
    ),
    (
        "Saving versus baseline",
        "Focus Saving %",
        "Planned saving of the selected S3 point against S0",
    ),
    ("Investment", "Focus Investment", "One-off relocation investment of the selected S3 point"),
    ("Payback (years)", "Focus Payback Years", "Simple payback of the selected S3 point"),
    (
        "Simulated lead time (h)",
        "Focus Lead Time h",
        "Mean simulated lead time of the selected S3 point",
    ),
]
NL = chr(10)
CARDS = [  # (target page, icon, title, description)
    ("exec", "chart", "Executive" + NL + "Overview", "Cost, saving, payback, frontier."),
    ("flow", "layers", "Material" + NL + "Flow", "Flows, distances, vehicle metres."),
    ("layout", "grid", "Layout" + NL + "Performance", "What moves, solver status, load."),
    ("sim", "calendar", "Simulation" + NL + "Results", "Means, intervals, paired differences."),
    ("fin", "shield", "Financial" + NL + "Impact", "Investment and simple payback."),
    ("meth", "info", "Methodology" + NL + "& Data", "Definitions, premises, limitations."),
]


def home_page() -> dict:
    """The Home page: the chain in one picture, the question, one KPI per stage, then navigation.

    Text boxes are sized with room for Desktop's inner padding (about 14 px).
    """
    m = meta()
    v: list[dict] = []
    # the page title text box is the full-width Deep Forest band; logo and wordmark sit on it
    v.append(
        _spec(
            "title",
            "rich",
            [0, 0, 1280, 56],
            fill=FOREST,
            align="center",
            paras=[[_t(TITLE, SERIF, "18pt", IVORY)]],
        )
    )
    brand = header("home")[:2]  # logo, wordmark: same as every page
    v += [{**b, "id": "h_" + b["id"][2:]} for b in brand]
    if HERO_SRC.exists():
        v.append(
            _spec(
                "h_cover",
                "image",
                [0, 56, 1280, 344],
                res="home-hero.jpg",
                alt="FlowForge SLP cover picture",
            )
        )
    else:  # no cover supplied yet: a plain Deep Forest panel keeps the stage strip readable
        v.append(
            _spec(
                "h_cover",
                "rich",
                [0, 56, 1280, 344],
                fill=FOREST,
                paras=[[_t(" ", SANS, "10pt", IVORY)]],
            )
        )
    for i, (label, x, w) in enumerate(STAGES):
        v.append(
            _spec(
                f"h_stage_{i}",
                "rich",
                [x, 366, w, 34],
                paras=[[_t(label, SANS, "10pt", IVORY, "bold")]],
            )
        )
    v.append(
        _spec(
            "h_hero_title",
            "rich",
            [20, 406, 660, 54],
            paras=[
                [_t("Which layout should we build, and does it pay back?", SERIF, "24pt", FOREST)]
            ],
        )
    )
    v.append(
        _spec(
            "h_hero_text",
            "rich",
            [690, 408, 570, 54],
            paras=[
                [
                    _t(
                        "Every layout is compared on planned handling cost, simulated lead time "
                        "with intervals, and investment payback. All data is synthetic.",
                        SANS,
                        "10pt",
                        INK,
                    )
                ]
            ],
        )
    )
    for i, (title, measure, alt) in enumerate(HOME_KPIS):
        v.append(
            _spec(
                f"h_kpi_{i}",
                "card",
                [20 + i * 250, 466, 238, 80],
                title=title,
                measures=[measure],
                alt=alt,
            )
        )
    top = 554
    cw = (1240 - 12 * (len(CARDS) - 1)) // len(CARDS)  # six cards across the 1240 px content width
    for i, (target, ic, title, desc) in enumerate(CARDS):
        x = 20 + i * (cw + 12)
        flat = " ".join(title.split())
        # three visuals per card: one filled, rounded text box (title and description, with a spacer
        # line where the icon sits), the icon, and a transparent button on top that makes the whole
        # card clickable (a filled button on top would hide the text and the icon)
        v.append(
            _spec(
                f"h_card_{i}",
                "rich",
                [x, top, cw, 120],
                fill=FOREST,
                radius=6,
                paras=[[_t(" ", SANS, "16pt", IVORY)]]
                + [[_t(line, SANS, "11pt", IVORY, "bold")] for line in title.split("\n")]
                + [[_t(desc, SANS, "9pt", SAGE_LIGHT)]],
            )
        )
        v.append(
            _spec(
                f"h_card_icon_{i}",
                "image",
                [x + 6, top + 8, 24, 24],
                res=f"icon-{ic}-ivory.svg",
                alt=flat,
            )
        )
        v.append(
            _spec(
                f"h_card_btn_{i}",
                "nav",
                [x, top, cw, 120],
                target=target,
                label="",
                style="ghost",
                alt=f"Open {flat}",
            )
        )
    items = [
        ("Synthetic data", f"Dataset {m['dataset']}; nothing is measured in a real plant"),
        ("Study", f"{m['scenarios']} scenarios, {m['reps']} replications, common random numbers"),
        ("Selected layout", f"{m['selected']} (owner decision); change it in the scenario slicer"),
    ]
    for i, (head, text) in enumerate(items):
        x = 20 + i * 420
        v.append(
            _spec(
                f"h_meta_{i}",
                "rich",
                [x, 640, 400, 46],
                paras=[[_t(head, SANS, "9pt", FOREST, "bold")], [_t(text, SANS, "9pt", INK)]],
            )
        )
    v.append(_spec("footer", "textbox", [20, 690, 1240, 28], text="footer"))
    return {
        "id": "home",
        "title": f"Home | {TITLE}",
        "question": "Where do I start, and which page answers my question?",
        "decisions": [],
        "chrome": False,
        "visuals": v,
    }


# ------------------------------------------------------------------------------ visual rendering
def _container(
    alt: str | None, bg: str | None = None, border: str | None = None, radius: int = 0
) -> dict:
    c: dict = {
        "visualHeader": [{"properties": {"show": _lit(False)}}],
        # the theme turns visual titles on for every visual; on a text box that adds an empty
        # title row (about 28 px) above the content, which pushed the header band down
        "title": [{"properties": {"show": _lit(False)}}],
    }
    if bg:
        c["background"] = [
            {"properties": {"show": _lit(True), "color": _fill(bg), "transparency": _lit(0)}}
        ]
    else:
        c["background"] = [{"properties": {"show": _lit(False)}}]
    if border:
        c["border"] = [
            {
                "properties": {
                    "show": _lit(True),
                    "color": _fill(border),
                    "radius": _lit(radius),
                    "width": _lit(1),
                }
            }
        ]
    else:
        c["border"] = [{"properties": {"show": _lit(False)}}]
    if alt:
        c["general"] = [{"properties": {"altText": _lit(alt)}}]
    return c


def _runs(paras, align: str | None = None) -> list[dict]:
    out = []
    for runs in paras:
        p: dict = {"textRuns": []}
        for text, st in runs:
            style = {k: v for k, v in st.items()}
            p["textRuns"].append({"value": text, "textStyle": style})
        if align:
            p["horizontalTextAlignment"] = align
        out.append(p)
    return out


def visual(v: dict, page_ids: dict[str, str]) -> dict:
    """Render a chrome spec visual ('rect', 'image', 'rich' or 'nav') as a PBIR visual body."""
    kind = v["type"]
    if kind == "rect":  # an empty text box: its container background and border draw the rectangle
        return {
            "visualType": "textbox",
            "objects": {
                "general": [{"properties": {"paragraphs": [{"textRuns": [{"value": " "}]}]}}]
            },
            "visualContainerObjects": _container(None, v["fill"], None, v.get("radius", 0)),
        }
    if kind == "rich":
        return {
            "visualType": "textbox",
            "objects": {
                "general": [{"properties": {"paragraphs": _runs(v["paras"], v.get("align"))}}]
            },
            # a text box can carry its own filled, rounded background (no separate rectangle)
            "visualContainerObjects": _container(
                None,
                v.get("fill"),
                v["fill"] if v.get("fill") and v.get("radius") else None,
                v.get("radius", 0),
            ),
        }
    if kind == "image":
        return {
            "visualType": "image",
            "objects": {
                "general": [
                    {
                        "properties": {
                            "imageUrl": {
                                "expr": {
                                    "ResourcePackageItem": {
                                        "PackageName": "RegisteredResources",
                                        "PackageType": 1,
                                        "ItemName": v["res"],
                                    }
                                }
                            }
                        }
                    }
                ],
                # fill the box edge to edge (the default fit left a margin around the picture)
                "imageScaling": [{"properties": {"imageScalingType": _lit("Fill")}}],
            },
            "visualContainerObjects": {
                **_container(v.get("alt")),
                "padding": [
                    {
                        "properties": {
                            "top": _lit(0),
                            "bottom": _lit(0),
                            "left": _lit(0),
                            "right": _lit(0),
                        }
                    }
                ],
            },
        }
    assert kind == "nav", kind
    style = v["style"]
    fill, text_color, outline = {
        "header": (FOREST_HOVER, IVORY, None),
        "tab_on": (FOREST, IVORY, None),
        "tab": (PAPER, INK, BORDER),
        "ghost": (None, IVORY, None),  # transparent: sits over a Home card to make it clickable
    }[style]
    objects: dict = {
        "icon": [{"properties": {"shapeType": _lit("blank")}}],
        "text": [
            {
                "properties": {
                    "show": _lit(bool(v["label"])),
                    "text": _lit(v["label"]),
                    "fontColor": _fill(text_color),
                    "fontSize": _lit(11),
                    "fontFamily": _lit(SANS),
                    "bold": _lit(style == "tab_on"),
                    "horizontalAlignment": _lit("center"),
                }
            }
        ],
        "fill": [
            {
                "properties": {
                    "show": _lit(fill is not None),
                    **({"fillColor": _fill(fill), "transparency": _lit(0)} if fill else {}),
                }
            }
        ],
        "outline": [
            {
                "properties": {
                    "show": _lit(outline is not None),
                    **({"lineColor": _fill(outline), "weight": _lit(1)} if outline else {}),
                }
            }
        ],
        "shape": [{"properties": {"roundEdge": _lit(6)}}],
    }
    # Desktop writes `show` in an entry without a selector and the state's properties (text,
    # colors, font) in a second entry under the default state; icon is only the default state.
    objects["icon"][0]["selector"] = {"id": "default"}
    for name in ("text", "fill", "outline"):
        props = objects[name][0]["properties"]
        show = {"show": props.pop("show")}
        objects[name] = [{"properties": show}]
        if props:
            objects[name].append({"properties": props, "selector": {"id": "default"}})
    container = _container(v.get("alt"))
    container["visualLink"] = [
        {
            "properties": {
                "show": _lit(True),
                "type": _lit("PageNavigation"),
                "navigationSection": _lit(page_ids[v["target"]]),
            }
        }
    ]
    return {"visualType": "actionButton", "objects": objects, "visualContainerObjects": container}
