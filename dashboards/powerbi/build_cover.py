"""Prepare the Home page cover picture from the author's illustration.

    python dashboards/powerbi/build_cover.py

The source (assets/flowforge-hero-source.png, supplied by the author) is the Home cover. It is
cropped to the Home band (1280 x 344), keeping its proportions. The stage strip (Plan, Optimize,
Simulate) is a separate Deep Forest box under the picture, so nothing is covered.
Written to assets/brand/home-hero.jpg. Until the source image exists, build_chrome.py draws a
Deep Forest panel instead.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "assets" / "flowforge-hero-source.png"
OUT = HERE / "assets" / "brand" / "home-hero.jpg"
BAND_W, BAND_H = 1280, 344  # Home band on the 1280 x 720 canvas
CROP_TOP = 0.097  # share of the source height cut from the top (keeps the layout labels)
SCALE = 2  # written at twice the band size for a sharp picture


def build(source: Path = SOURCE, out: Path = OUT) -> Path:
    im = Image.open(source).convert("RGB")
    w, h = im.size
    crop_h = round(w * BAND_H / BAND_W)
    top = round(h * CROP_TOP)
    im = im.crop((0, top, w, top + crop_h)).resize((BAND_W * SCALE, BAND_H * SCALE), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=86, optimize=True, progressive=False)
    return out


if __name__ == "__main__":
    print(build())
