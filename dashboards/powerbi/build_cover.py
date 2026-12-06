"""Prepare the Home page cover picture from the author's illustration.

    python dashboards/powerbi/build_cover.py

The source (assets/flowforge-hero-source.png, supplied by the author) is the Home cover. It is
cropped to the Home band (1280 x 300) and gets a Deep Forest strip along its bottom edge, where
the Home page names each stage (Plan, Optimize, Simulate). Same treatment as the P4 cover.
Written to assets/brand/home-hero.jpg. Until the source image exists, build_chrome.py draws a
Deep Forest panel instead.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "assets" / "flowforge-hero-source.png"
OUT = HERE / "assets" / "brand" / "home-hero.jpg"
BAND_W, BAND_H = 1280, 300  # Home band on the 1280 x 720 canvas
STRIP_H = 32  # stage label strip, in canvas pixels
FADE_H = 40  # soft fade above the strip
CROP_TOP = 0.12  # share of the source height cut from the top (keeps both faces and the box)
SCALE = 2  # written at twice the band size for a sharp picture


def build(source: Path = SOURCE, out: Path = OUT) -> Path:
    forest = json.loads((HERE / "tokens.json").read_text(encoding="utf-8"))["light"][
        "sa-forest-900"
    ]
    rgb = tuple(int(forest[i : i + 2], 16) for i in (1, 3, 5))
    im = Image.open(source).convert("RGB")
    w, h = im.size
    crop_h = round(w * BAND_H / BAND_W)
    top = round(h * CROP_TOP)
    im = im.crop((0, top, w, top + crop_h)).resize((BAND_W * SCALE, BAND_H * SCALE), Image.LANCZOS)
    cw, ch = im.size
    strip, fade = STRIP_H * SCALE, FADE_H * SCALE
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    y0 = ch - strip
    for i in range(fade):  # transparent to 45% forest
        alpha = round(115 * (i + 1) / fade)
        draw.line([(0, y0 - fade + i), (cw, y0 - fade + i)], fill=(*rgb, alpha))
    draw.rectangle([0, y0, cw, ch], fill=(*rgb, 230))  # 90% forest under the labels
    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=86, optimize=True, progressive=False)
    return out


if __name__ == "__main__":
    print(build())
