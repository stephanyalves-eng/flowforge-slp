"""Generate the Power BI theme files for the FlowForge SLP dashboard from the brand tokens.

    python dashboards/powerbi/build_theme.py

Every color is looked up in dashboards/powerbi/tokens.json (Stephany Alves Design System, light
theme, flattened); none is typed here, so no new palette value can enter. Two files are written:
IBM Plex Sans (brand font; installed on the author's machine) and Segoe UI (portable fallback
for viewers without IBM Plex). Copied from the SDL standard layout (powerbi-standard-layout).
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKENS = HERE / "tokens.json"
OUT = HERE / "themes"

FONTS = {
    "flowforge-theme.json": ("FlowForge SLP (IBM Plex Sans)", "IBM Plex Sans"),
    "flowforge-theme-segoe.json": ("FlowForge SLP (Segoe UI)", "Segoe UI"),
}


def _solid(color: str) -> dict:
    return {"solid": {"color": color}}


def build(font: str, name: str, tokens: dict) -> dict:
    t = tokens["light"]
    ink, muted, grid = t["sa-near-black"], t["sa-gray-600"], t["sa-gray-100"]
    card, border, page = t["sa-paper"], t["sa-gray-200"], t["sa-ivory"]
    return {
        "name": name,
        # first four follow the band order (low, medium, high, critical) with escalating meaning:
        # forest, sage, ochre, error red; the rest keep the categorical order
        "dataColors": [
            t["sa-forest-700"],
            t["sa-sage-500"],
            t["dv-cat-4"],
            t["sa-error-600"],
            t["dv-cat-3"],
            t["dv-cat-5"],
            t["dv-cat-7"],
            t["dv-cat-8"],
        ],
        "background": card,
        "foreground": ink,
        "tableAccent": t["sa-forest-700"],
        "good": t["dv-favorable"],
        "neutral": t["dv-neutral"],
        "bad": t["dv-unfavorable"],
        "minimum": t["dv-seq-1"],
        "center": t["dv-seq-4"],
        "maximum": t["dv-seq-7"],
        "null": t["dv-baseline"],
        "textClasses": {
            "callout": {"fontSize": 28, "fontFace": font, "color": t["sa-forest-900"]},
            "title": {"fontSize": 12, "fontFace": font, "color": ink},
            "header": {"fontSize": 12, "fontFace": font, "color": ink},
            "label": {"fontSize": 10, "fontFace": font, "color": t["sa-gray-700"]},
        },
        "visualStyles": {
            "page": {
                "*": {
                    "background": [{"color": _solid(page), "transparency": 0}],
                    # the area around the page (Desktop's margin, the service's letterbox) is Deep
                    # Forest so it reads as an extension of the header band instead of a cream gap
                    "outspace": [{"color": _solid(t["sa-forest-900"])}],
                }
            },
            "*": {
                "*": {
                    "background": [{"color": _solid(card), "transparency": 0}],
                    "border": [{"show": True, "color": _solid(border), "radius": 6}],
                    "dropShadow": [{"show": False}],
                    "title": [
                        {
                            "show": True,
                            "fontColor": _solid(ink),
                            "fontSize": 12,
                            "fontFamily": font,
                            "alignment": "left",
                        }
                    ],
                    "categoryAxis": [
                        {
                            "gridlineShow": False,
                            "labelColor": _solid(muted),
                            "fontFamily": font,
                            "fontSize": 10,
                        }
                    ],
                    "valueAxis": [
                        {
                            "gridlineShow": True,
                            "gridlineColor": _solid(grid),
                            "labelColor": _solid(muted),
                            "fontFamily": font,
                            "fontSize": 10,
                        }
                    ],
                    "legend": [{"labelColor": _solid(muted), "fontFamily": font, "fontSize": 10}],
                }
            },
        },
    }


def main() -> None:
    tokens = json.loads(TOKENS.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    for fname, (name, font) in FONTS.items():
        (OUT / fname).write_text(
            json.dumps(build(font, name, tokens), indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    print(f"wrote {len(FONTS)} themes to {OUT}")


if __name__ == "__main__":
    main()
