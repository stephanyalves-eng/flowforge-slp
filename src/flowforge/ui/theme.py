"""Visual tokens: SA Design System 2.0 from ``assets/brand/tokens.json``, else a neutral palette.

Without the tokens file the default Okabe-Ito palette is used and reported as a placeholder, so
nothing claims to be the brand when it is not.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

OKABE_ITO = (
    "#0072B2",  # blue
    "#E69F00",  # orange
    "#009E73",  # bluish green
    "#CC79A7",  # reddish purple
    "#56B4E9",  # sky blue
    "#D55E00",  # vermillion
    "#F0E442",  # yellow
    "#000000",  # black
)

ROOT = Path(__file__).resolve().parents[3]
BRAND_TOKENS = ROOT / "assets" / "brand" / "tokens.json"


@dataclass(frozen=True)
class Theme:
    name: str
    primary: str
    accent: str  # brand accent: decoration only, never a data or status colour
    background: str
    text: str
    categorical: tuple[str, ...]
    font_family: str
    is_brand: bool  # False: neutral placeholder palette
    muted: str = "#4D5560"
    grid: str = "#E3E5E8"
    border: str = "#D5D8DC"
    border_strong: str = "#7A828C"
    context: str = "#A0A6AD"  # greyed series: everything that is not the point being made
    sage: str = "#56B4E9"
    favorable: str = "#009E73"
    unfavorable: str = "#D55E00"
    info: str = "#0072B2"
    sequential: tuple[str, ...] = ("#EEF4F9", "#CFE3F1", "#9CC8E4", "#56B4E9", "#0072B2")
    font_mono: str = "Consolas, monospace"
    font_serif: str = "Georgia, serif"

    @property
    def status(self) -> str:
        return (
            f"{self.name} (tokens from assets/brand/tokens.json)"
            if self.is_brand
            else f"{self.name} (neutral placeholder; no brand tokens supplied)"
        )


DEFAULT_THEME = Theme(
    name="FlowForge neutral",
    primary="#0072B2",
    accent="#D55E00",
    background="#FFFFFF",
    text="#1F2933",
    categorical=OKABE_ITO,
    font_family="sans-serif",
    is_brand=False,
)


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    rgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_ratio(a: str, b: str) -> float:
    """WCAG contrast ratio between two ``#RRGGBB`` colours (1 to 21)."""
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _is_hex(v: Any) -> bool:
    return (
        isinstance(v, str)
        and len(v) == 7
        and v.startswith("#")
        and all(c in "0123456789abcdefABCDEF" for c in v[1:])
    )


def load_theme(path: Path | None = None) -> Theme:
    """Brand theme from ``assets/brand/tokens.json`` when it exists and is valid, else default."""
    p = path or BRAND_TOKENS
    if not p.exists():
        return DEFAULT_THEME
    raw = json.loads(p.read_text(encoding="utf-8"))
    colors: dict[str, Any] = raw.get("colors", {})
    fonts: dict[str, Any] = raw.get("fonts", {})
    d = DEFAULT_THEME

    def pick(key: str, default: str) -> str:
        return str(colors[key]) if _is_hex(colors.get(key)) else default

    def palette(key: str, default: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(c for c in colors.get(key, ()) if _is_hex(c)) or default

    theme = Theme(
        name=str(raw.get("name", "brand")),
        primary=pick("primary", d.primary),
        accent=pick("accent", d.accent),
        background=pick("background", d.background),
        text=pick("text", d.text),
        categorical=palette("categorical", OKABE_ITO),
        font_family=str(raw.get("font_family", fonts.get("sans", d.font_family))),
        is_brand=True,
        muted=pick("muted", d.muted),
        grid=pick("grid", d.grid),
        border=pick("border", d.border),
        border_strong=pick("border_strong", d.border_strong),
        context=pick("context", d.context),
        sage=pick("sage", d.sage),
        favorable=pick("favorable", d.favorable),
        unfavorable=pick("unfavorable", d.unfavorable),
        info=pick("info", d.info),
        sequential=palette("sequential", d.sequential),
        font_mono=str(fonts.get("mono", d.font_mono)),
        font_serif=str(fonts.get("serif", d.font_serif)),
    )
    for fg in (theme.text, theme.muted):
        if contrast_ratio(fg, theme.background) < 4.5:
            raise ValueError("brand text/background contrast is below WCAG AA (4.5:1)")
    return theme
