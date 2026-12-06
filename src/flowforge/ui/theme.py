"""Visual tokens: a neutral colour-blind-safe palette, replaced by brand tokens when provided.

The SA brand tokens are not in the repository (``assets/brand/README.md``), so nothing here
claims to be the brand: the default palette is Okabe-Ito and is reported as a placeholder.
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
    accent: str
    background: str
    text: str
    categorical: tuple[str, ...]
    font_family: str
    is_brand: bool  # False: neutral placeholder palette

    @property
    def status(self) -> str:
        return "brand tokens loaded" if self.is_brand else "neutral placeholder palette (no brand)"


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

# status colours that never rely on colour alone (charts also use text/dashes)
MOVED_COLOR = "#E69F00"
FIXED_COLOR = "#999999"
VIOLATION_COLOR = "#D55E00"
FLOW_COLOR = "#0072B2"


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
    cat = tuple(c for c in colors.get("categorical", ()) if _is_hex(c)) or OKABE_ITO

    def pick(key: str, default: str) -> str:
        return str(colors[key]) if _is_hex(colors.get(key)) else default

    theme = Theme(
        name=str(raw.get("name", "brand")),
        primary=pick("primary", DEFAULT_THEME.primary),
        accent=pick("accent", DEFAULT_THEME.accent),
        background=pick("background", DEFAULT_THEME.background),
        text=pick("text", DEFAULT_THEME.text),
        categorical=cat,
        font_family=str(raw.get("font_family", DEFAULT_THEME.font_family)),
        is_brand=True,
    )
    if contrast_ratio(theme.text, theme.background) < 4.5:
        raise ValueError("brand text/background contrast is below WCAG AA (4.5:1)")
    return theme
