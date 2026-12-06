"""CSS and header markup built from the theme tokens (SA Design System 2.0 when supplied).

Rules followed: one accent (Deep Forest) for actions, Mineral Bronze only as a thin section
marker, cards with a 1 px border and no shadow or gradient, rows-only table lines, mono small
labels, serif titles, no decoration without function. Fonts are a local stack (no remote font
requests); IBM Plex and Newsreader are used when installed, with Segoe UI and Georgia as fallback.
"""

from __future__ import annotations

import base64
from html import escape
from pathlib import Path

from flowforge.ui.theme import Theme

ROOT = Path(__file__).resolve().parents[3]
MONOGRAM = ROOT / "assets" / "brand" / "sa-monogram-c2-forest.svg"
WORDMARK = "SIGNAL & STRUCTURE"
LAB = "Synthetic Decision Lab"


def monogram_data_uri(path: Path = MONOGRAM) -> str:
    if not path.exists():
        return ""
    return "data:image/svg+xml;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def css(t: Theme) -> str:
    return f"""
<style>
:root {{
  --ff-primary: {t.primary}; --ff-accent: {t.accent}; --ff-bg: {t.background};
  --ff-text: {t.text}; --ff-muted: {t.muted}; --ff-border: {t.border};
  --ff-context: {t.context}; --ff-sage: {t.sage};
}}
html, body, [data-testid="stAppViewContainer"], .stApp {{
  font-family: {t.font_family}; color: var(--ff-text);
}}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stMainBlockContainer"], .block-container {{
  max-width: 1280px; padding-top: 1.2rem; padding-bottom: 3rem;
}}
h1, h2, h3 {{ font-family: {t.font_serif}; color: var(--ff-primary); letter-spacing: -0.01em; }}
h1 {{ font-weight: 600; font-size: 2.1rem; padding-top: 0.2rem; }}
h2 {{ font-weight: 600; font-size: 1.45rem; }}
h3 {{ font-weight: 600; font-size: 1.15rem; }}
.ff-band {{
  display: flex; align-items: center; gap: 14px; background: var(--ff-primary);
  color: var(--ff-bg); padding: 10px 18px; border-radius: 6px; margin-bottom: 1.4rem;
}}
.ff-band img {{ width: 34px; height: 34px; background: var(--ff-bg); border-radius: 6px;
  padding: 3px; }}
.ff-band .ff-name {{ font-family: {t.font_serif}; font-size: 1.15rem; font-weight: 600; }}
.ff-band .ff-sub {{ font-family: {t.font_mono}; font-size: 0.68rem; letter-spacing: 0.12em;
  text-transform: uppercase; opacity: 0.85; }}
.ff-band .ff-chip {{ margin-left: auto; font-family: {t.font_mono}; font-size: 0.68rem;
  letter-spacing: 0.1em; text-transform: uppercase; border: 1px solid var(--ff-sage);
  color: var(--ff-bg); padding: 3px 10px; border-radius: 999px; }}
.ff-rule {{ width: 48px; height: 2px; background: var(--ff-accent); margin: 0.4rem 0 0.2rem; }}
.ff-kicker {{ font-family: {t.font_mono}; font-size: 0.72rem; letter-spacing: 0.12em;
  text-transform: uppercase; color: var(--ff-muted); }}
.ff-lede {{ font-size: 1.08rem; line-height: 1.55; color: var(--ff-muted); max-width: 62ch; }}
.ff-card {{ border: 1px solid var(--ff-border); border-radius: 6px; padding: 14px 16px;
  background: var(--ff-bg); height: 100%; }}
.ff-card b {{ font-family: {t.font_serif}; font-size: 1.05rem; color: var(--ff-primary); }}
.ff-card p {{ margin: 4px 0 0; color: var(--ff-muted); font-size: 0.9rem; line-height: 1.45; }}
.ff-notice {{ font-family: {t.font_mono}; font-size: 0.72rem; color: var(--ff-muted);
  letter-spacing: 0.04em; border-bottom: 1px solid var(--ff-border); padding: 2px 0 12px;
  margin: 0 0 1.2rem; }}
[data-testid="stMetric"] {{
  border: 1px solid var(--ff-border); border-radius: 6px; padding: 12px 14px;
  background: var(--ff-bg);
}}
[data-testid="stMetricLabel"] p {{ font-family: {t.font_mono}; font-size: 0.7rem;
  text-transform: uppercase; letter-spacing: 0.08em; color: var(--ff-muted); }}
[data-testid="stMetricValue"] {{ font-family: {t.font_serif}; color: var(--ff-primary);
  font-weight: 600; font-size: 1.7rem; }}
[data-testid="stMetricValue"] > div {{ white-space: normal; overflow: visible;
  text-overflow: clip; overflow-wrap: anywhere; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p, .stCaption {{
  color: var(--ff-muted); opacity: 1; }}
[data-testid="stAlert"] {{ border-radius: 6px; border: 1px solid var(--ff-border); }}
[data-testid="stSidebarNav"] a, [data-testid="stSidebar"] a {{ border-radius: 6px; }}
[data-testid="stSidebar"] {{ border-right: 0; }}
[data-testid="stFormSubmitButton"] button {{
  border-radius: 6px; font-weight: 600;
}}
:focus-visible {{ outline: 2px solid var(--ff-primary) !important; outline-offset: 2px; }}
[data-testid="stExpander"] {{ border: 1px solid var(--ff-border); border-radius: 6px; }}
[data-testid="stDataFrame"] {{ border: 1px solid var(--ff-border); border-radius: 6px; }}
@media (max-width: 760px) {{
  .ff-band {{ flex-wrap: wrap; }} .ff-band .ff-chip {{ margin-left: 0; }}
}}
</style>
"""


def header(t: Theme, project: str = "FlowForge SLP") -> str:
    logo = monogram_data_uri()
    img = f'<img src="{logo}" alt="">' if logo else ""
    return (
        f'<div class="ff-band" role="banner">{img}<div>'
        f'<div class="ff-name">{escape(project)}</div>'
        f'<div class="ff-sub">{escape(WORDMARK)} | {escape(LAB)}</div></div>'
        f'<span class="ff-chip">Synthetic data</span></div>'
    )


def title_block(title: str, kicker: str | None = None) -> str:
    k = f'<div class="ff-kicker">{escape(kicker)}</div>' if kicker else ""
    return f'{k}<div class="ff-rule"></div>'


def notice(text: str) -> str:
    return f'<div class="ff-notice">{escape(text)}</div>'
