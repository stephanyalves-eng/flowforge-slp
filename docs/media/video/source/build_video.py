"""Render the FlowForge SLP portfolio video (1920x1080, 30 fps, H.264 + AAC).

Run from the repository root:

    python docs/media/video/source/build_video.py            # full render
    python docs/media/video/source/build_video.py --stills   # key frames only, as PNG, for review

Inputs: narration.json (script), docs/media/shots/*.png (app captures), data/processed/study
(committed study; every figure on screen is read from it and the narration figures are checked
against it), assets/sa-monogram-1024.png (SA monogram, rasterized from assets/brand).

Narration: for each cue, narration/<id>.wav|.mp3|.m4a is used when present (a recorded or
neural voice). Otherwise a draft clip is made with the Windows System.Speech voice named by
--draft-voice. Timing, subtitles and motion follow the clip lengths, so replacing clips and
re-running keeps everything in sync.

Needs: Python 3.11+, Pillow, numpy, pandas, imageio-ffmpeg; IBM Plex Sans, IBM Plex Mono and
Newsreader installed (Windows font folders are searched).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import wave
from dataclasses import dataclass, field
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

SRC = Path(__file__).resolve().parent
OUT = SRC.parent
ROOT = SRC.parents[3]
SHOTS = ROOT / "docs" / "media" / "shots"
STUDY = ROOT / "data" / "processed" / "study"
DATASET = ROOT / "data" / "synthetic" / "FF-SLP-002"
CACHE = SRC / ".cache"
NARR = SRC / "narration"
FF = imageio_ffmpeg.get_ffmpeg_exe()

W, H, FPS, SR = 1920, 1080, 30, 48000
NAME = "flowforge-slp-portfolio"

# SA Design System 2.0 (brief values; tokens.json for text, muted and grid)
FOREST, SAGE, IVORY, BRONZE = "#06402B", "#8FAF9E", "#F6F3E8", "#C97A3A"
TEXT, MUTED, GRID, APPBG = "#2B2F2E", "#4F615A", "#E2DCCB", "#FBF9F4"

# timing (seconds)
LEAD, GAP, TAIL, XFADE = 0.45, 0.25, 0.5, 0.45
# narration clean-up: rumble high-pass, light non-local-means denoise (removes the clone's mic
# hiss in pauses, -68 to -87 dB, without dulling speech above 5 kHz), loudness to -16 LUFS
AUDIO_CHAIN = "highpass=f=80,anlmdn=s=0.0005:p=0.002:r=0.006:m=15,loudnorm=I=-16:TP=-1.5:LRA=11"


# ----------------------------------------------------------------------------- helpers
def hexrgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def mix(c1: str, c2: str, a: float) -> tuple[int, int, int]:
    """Colour c1 blended over c2 with opacity a."""
    a = max(0.0, min(1.0, a))
    x, y = hexrgb(c1), hexrgb(c2)
    return tuple(round(y[i] + (x[i] - y[i]) * a) for i in range(3))  # type: ignore[return-value]


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (6 * t - 15) + 10)  # smootherstep


def fade(t: float, t0: float, dur: float = 0.45) -> float:
    return ease((t - t0) / dur)


def lerp(a: float, b: float, e: float) -> float:
    return a + (b - a) * e


def ffrun(*args: object) -> None:
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", *map(str, args)], check=True)


_FONT_DIRS = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
    Path("C:/Windows/Fonts"),
    Path.home() / ".fonts",
    Path("/usr/share/fonts"),
    Path("/Library/Fonts"),
]
_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(file: str, size: int) -> ImageFont.FreeTypeFont:
    key = (file, size)
    if key not in _font_cache:
        for d in _FONT_DIRS:
            hits = list(d.rglob(file)) if d.is_dir() else []
            if hits:
                _font_cache[key] = ImageFont.truetype(str(hits[0]), size)
                break
        else:
            sys.exit(f"Font {file} not found; install IBM Plex Sans/Mono and Newsreader.")
    return _font_cache[key]


def serif(s: int) -> ImageFont.FreeTypeFont:
    return font("Newsreader-Medium.ttf", s)


def serif_i(s: int) -> ImageFont.FreeTypeFont:
    return font("Newsreader-Italic.ttf", s)


def sans(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-Regular.ttf", s)


def sans_m(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-Medium.ttf", s)


def sans_sb(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexSans-SemiBold.ttf", s)


def mono(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexMono-Regular.ttf", s)


def mono_m(s: int) -> ImageFont.FreeTypeFont:
    return font("IBMPlexMono-Medium.ttf", s)


def wrap(text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if f.getlength(trial) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def tracked(d: ImageDraw.ImageDraw, xy, text, f, fill, track=0.12, anchor="l"):
    """Letter-spaced text (mono kickers). anchor: l, m or r on the x axis; y is the top."""
    x, y = xy
    total = sum(f.getlength(c) for c in text) + track * f.size * (len(text) - 1)
    x = x - total / 2 if anchor == "m" else x - total if anchor == "r" else x
    for c in text:
        d.text((x, y), c, font=f, fill=fill)
        x += f.getlength(c) + track * f.size
    return total


# ----------------------------------------------------------------------------- data
@dataclass
class Facts:
    n_departments: int
    n_products: int
    n_flows: int
    n_transporters: int
    n_scenarios: int
    replications: int
    sc: pd.DataFrame
    fin: pd.DataFrame
    lead: pd.DataFrame
    transit_k3_min: float
    transit_k3_ci_excl0: bool
    overloaded: list[str]
    offered: dict[str, float] = field(default_factory=dict)


def load_facts() -> Facts:
    sc = pd.read_csv(STUDY / "scenarios.csv").set_index("scenario_id")
    fin = pd.read_csv(STUDY / "financials.csv").set_index("scenario_id")
    summ = pd.read_csv(STUDY / "simulation_summary.csv")
    paired = pd.read_csv(STUDY / "simulation_paired.csv")
    off = pd.read_csv(STUDY / "offered_load.csv")
    meta = json.loads((STUDY / "study_meta.json").read_text(encoding="utf-8"))
    assert meta["is_synthetic"] is True
    lead = summ[summ.metric == "lead_time_h_mean"].set_index("scenario_id")
    tr = paired[(paired.metric == "transit_time_h_mean") & (paired.scenario_id == "S3-K3")].iloc[0]
    base_off = off[off.scenario_id == "S0"].set_index("department_id").offered_load
    res = pd.read_csv(DATASET / "resources.csv")
    return Facts(
        n_departments=len(pd.read_csv(DATASET / "departments.csv")),
        n_products=len(pd.read_csv(DATASET / "products.csv")),
        n_flows=len(pd.read_csv(DATASET / "flows.csv")),
        n_transporters=int((res.resource_type == "transporter").sum()),
        n_scenarios=len(sc),
        replications=int(meta["simulation"]["replications"]),
        sc=sc,
        fin=fin,
        lead=lead,
        transit_k3_min=float(tr.mean_diff) * 60,
        transit_k3_ci_excl0=bool(tr.ci_excludes_zero),
        overloaded=list(base_off[base_off > 1].index),
        offered=base_off.to_dict(),
    )


def check_narration(f: Facts) -> None:
    """The narration states these figures in words; stop if the study no longer supports them."""
    red = lambda s: round(100 * (1 - f.sc.loc[s, "relative_to_baseline"]))  # noqa: E731
    checks = {
        "ten departments": f.n_departments == 10,
        "six products": f.n_products == 6,
        "forty-seven material flows": f.n_flows == 47,
        "eight scenarios": f.n_scenarios == 8,
        "thirty replications": f.replications == 30,
        "global optimum -48%": red("S2") == 48 and f.sc.loc["S2", "status"] == "OPTIMAL",
        "global optimum moves seven": f.sc.loc["S2", "relocated_departments"] == 7,
        "three moves -35%": red("S3-K3") == 35 and f.sc.loc["S3-K3", "relocated_departments"] == 3,
        "payback about 2.3 years": round(f.fin.loc["S3-K3", "payback_years"], 1) == 2.3,
        "lead time near 27 h in every layout": all(abs(v - 27) < 0.5 for v in f.lead["mean"]),
        "two overloaded departments": len(f.overloaded) == 2,
        "transit falls by less than a minute": -1 < f.transit_k3_min < 0 and f.transit_k3_ci_excl0,
        "S3 frontier proven optimal": all(
            f.sc.loc[s, "status"] == "OPTIMAL" for s in f.sc.index if s.startswith("S3")
        ),
    }
    bad = [k for k, ok in checks.items() if not ok]
    if bad:
        sys.exit(f"Narration no longer matches the study: {bad}")
    print(f"narration figures verified against the study ({len(checks)} checks)")


# ----------------------------------------------------------------------------- audio
def draft_tts(text: str, voice: str, rate: int) -> Path:
    key = hashlib.sha1(f"{voice}|{rate}|{text}".encode()).hexdigest()[:16]
    out = CACHE / f"tts_{key}.wav"
    if out.exists():
        return out
    CACHE.mkdir(exist_ok=True)
    txt = CACHE / f"tts_{key}.txt"
    txt.write_text(text, encoding="utf-8")
    ps = (
        "Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.SelectVoice('{voice}');$s.Rate={rate};"
        f"$s.SetOutputToWaveFile('{out}');"
        f"$s.Speak([IO.File]::ReadAllText('{txt}'));$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    return out


def decode(path: Path) -> np.ndarray:
    """Decode any audio file to 48 kHz mono float32 (cached)."""
    key = hashlib.sha1(f"{path}|{path.stat().st_mtime_ns}".encode()).hexdigest()[:16]
    wav = CACHE / f"pcm_{key}.wav"
    if not wav.exists():
        CACHE.mkdir(exist_ok=True)
        ffrun("-i", path, "-ac", 1, "-ar", SR, "-sample_fmt", "s16", wav)
    with wave.open(str(wav)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


def edge_fades(a: np.ndarray, ms: float = 25) -> np.ndarray:
    """Short raised-cosine fades so no clip starts or stops on a non-zero sample."""
    n = min(int(SR * ms / 1000), len(a) // 2)
    if n:
        r = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n, dtype=np.float32))
        a = a.copy()
        a[:n] *= r
        a[-n:] *= r[::-1]
    return a


def trim_quiet(a: np.ndarray, thr_db: float = -50, pad: float = 0.12) -> np.ndarray:
    """Trim leading/trailing silence with a low threshold and a generous pad (draft clips)."""
    loud = np.flatnonzero(np.abs(a) > 10 ** (thr_db / 20))
    if len(loud):
        p = int(pad * SR)
        a = a[max(0, loud[0] - p) : loud[-1] + p]
    return edge_fades(a)


@dataclass
class Cue:
    id: str
    text: str
    caption: str
    start: float = 0.0
    end: float = 0.0
    show_end: float = 0.0  # subtitle end: 0.15 s after speech, never past the next cue


@dataclass
class Scene:
    id: str
    cues: list[Cue]
    start: float = 0.0
    end: float = 0.0
    segments: list[tuple[float, np.ndarray]] = field(default_factory=list)

    def c(self, i: int) -> float:
        """Start time of the scene's i-th cue, relative to the scene."""
        return self.cues[i].start - self.start


def scene_text(scene: dict) -> str:
    return " ".join(c["text"] for c in scene["cues"])


def recorded_label() -> str:
    meta = NARR / "voice.json"
    if meta.exists():
        m = json.loads(meta.read_text(encoding="utf-8"))
        return f"{m['provider']} voice '{m['voice']}' ({m['model_id']}, one take per scene)"
    return "recorded takes"


def elevenlabs_takes(voice_name: str, model: str, stability: float, similarity: float, speed: float) -> None:
    """Write narration/scene_<id>.mp3 and its character timings for scenes that have no take yet.

    One continuous take per scene keeps the prosody natural; the character timestamps place the
    subtitles. The API key is read from ELEVENLABS_API_KEY and never stored. Delete a scene's
    .mp3 and .json to regenerate it.
    """
    import base64
    import urllib.error
    import urllib.request

    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        sys.exit("Set ELEVENLABS_API_KEY in this shell to generate ElevenLabs narration.")
    hdr = {"xi-api-key": key, "Content-Type": "application/json", "User-Agent": "flowforge-video/1.0"}

    def call(req):
        try:
            with urllib.request.urlopen(req) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            sys.exit(f"ElevenLabs {e.code} on {req.full_url.split('?')[0]}: {e.read().decode(errors='replace')[:500]}")

    voices = json.loads(call(urllib.request.Request("https://api.elevenlabs.io/v1/voices", headers=hdr)))["voices"]
    match = [v for v in voices if v["name"].strip().lower() == voice_name.strip().lower()]
    if not match:
        sys.exit(f"Voice {voice_name!r} not found. Voices: {[v['name'] for v in voices]}")
    vid = match[0]["voice_id"]
    scenes = json.loads((SRC / "narration.json").read_text(encoding="utf-8"))["scenes"]
    texts = [scene_text(sc) for sc in scenes]
    NARR.mkdir(exist_ok=True)
    settings = {"stability": stability, "similarity_boost": similarity, "style": 0.0,
                "use_speaker_boost": False, "speed": speed}
    for i, sc in enumerate(scenes):
        mp3, js = NARR / f"scene_{sc['id']}.mp3", NARR / f"scene_{sc['id']}.json"
        if mp3.exists() and js.exists():
            continue
        body = {"text": texts[i], "model_id": model, "voice_settings": settings,
                "previous_text": texts[i - 1] if i else None,
                "next_text": texts[i + 1] if i + 1 < len(texts) else None}
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}/with-timestamps?output_format=mp3_44100_128"
        res = json.loads(call(urllib.request.Request(url, data=json.dumps(body).encode(), headers=hdr, method="POST")))
        mp3.write_bytes(base64.b64decode(res["audio_base64"]))
        js.write_text(json.dumps({"text": texts[i], "alignment": res["alignment"]}), encoding="utf-8")
        print(f"  ElevenLabs take for scene {sc['id']} written")
    (NARR / "voice.json").write_text(json.dumps(
        {"provider": "ElevenLabs", "voice": voice_name, "model_id": model, **settings,
         "takes": "one per scene, with character timestamps"}, indent=2), encoding="utf-8")


def build_timeline(voice: str, rate: int) -> tuple[list[Scene], float, str]:
    spec = json.loads((SRC / "narration.json").read_text(encoding="utf-8"))
    scenes, t, sources = [], 0.0, set()
    for s in spec["scenes"]:
        cues = [Cue(c["id"], c["text"], c.get("caption", c["text"])) for c in s["cues"]]
        sc = Scene(s["id"], cues, start=t)
        t += LEAD
        mp3, js = NARR / f"scene_{s['id']}.mp3", NARR / f"scene_{s['id']}.json"
        if mp3.exists() and js.exists():
            sources.add(recorded_label())
            al = json.loads(js.read_text(encoding="utf-8"))
            text, st, en = al["text"], al["alignment"]["character_start_times_seconds"], \
                al["alignment"]["character_end_times_seconds"]
            if text != scene_text(s):
                sys.exit(f"Scene {s['id']}: narration.json changed; delete {mp3.name} and {js.name} to regenerate.")
            audio = decode(mp3)
            t0 = max(0.0, st[0] - 0.15)
            t1 = min(len(audio) / SR, en[-1] + 0.35)
            seg = edge_fades(audio[int(t0 * SR) : int(t1 * SR)], 30)
            pos = 0
            for cue, c in zip(cues, s["cues"], strict=True):
                i = text.index(c["text"], pos)
                j = i + len(c["text"]) - 1
                pos = j + 1
                cue.start, cue.end = t + st[i] - t0, t + en[j] - t0
            sc.segments.append((t, seg))
            t += len(seg) / SR
        else:
            for cue, c in zip(cues, s["cues"], strict=True):
                rec = next((p for e in ("wav", "mp3", "m4a") if (p := NARR / f"{c['id']}.{e}").exists()), None)
                sources.add("recorded clips" if rec else f"draft ({voice})")
                seg = trim_quiet(decode(rec or draft_tts(c["text"], voice, rate)))
                cue.start, cue.end = t + 0.1, t + len(seg) / SR - 0.1
                sc.segments.append((t, seg))
                t += len(seg) / SR + GAP
            t -= GAP
        t += TAIL + float(s.get("hold", 0))
        sc.end = t
        scenes.append(sc)
    allc = [c for sc in scenes for c in sc.cues]
    for c, nxt in zip(allc, [*allc[1:], None], strict=True):
        c.show_end = c.end + 0.15 if nxt is None else min(c.end + 0.15, nxt.start - 0.04)
    return scenes, t, " + ".join(sorted(sources))


def write_narration(scenes: list[Scene], total: float) -> Path:
    buf = np.zeros(int(math.ceil(total * SR)) + SR, dtype=np.float32)
    for s in scenes:
        for t, seg in s.segments:
            i = int(round(t * SR))
            buf[i : i + len(seg)] += seg
    pcm = (np.clip(buf[: int(total * SR)], -1, 1) * 32767).astype(np.int16)
    out = CACHE / "narration_raw.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    clean = CACHE / "narration.wav"
    ffrun("-i", out, "-af", AUDIO_CHAIN, "-ar", SR, clean)
    return clean


def ts(t: float, sep: str) -> str:
    ms = round(t * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}{sep}{ms:03}"


def write_subtitles(scenes: list[Scene]) -> None:
    """SRT and VTT: at most two lines of about 46 characters; longer cues are split in time."""
    import textwrap

    srt, vtt, n = [], ["WEBVTT", ""], 0
    for c in (c for s in scenes for c in s.cues):
        lines = textwrap.wrap(c.caption, 46)
        chunks = [lines[i : i + 2] for i in range(0, len(lines), 2)]
        total = sum(len(" ".join(ch)) for ch in chunks)
        t0, span = c.start, c.show_end - c.start
        for ch in chunks:
            t1 = t0 + span * len(" ".join(ch)) / total
            n += 1
            srt += [str(n), f"{ts(t0, ',')} --> {ts(t1, ',')}", *ch, ""]
            vtt += [f"{ts(t0, '.')} --> {ts(t1, '.')}", *ch, ""]
            t0 = t1
    (OUT / f"{NAME}.en.srt").write_text("\n".join(srt), encoding="utf-8")
    (OUT / f"{NAME}.en.vtt").write_text("\n".join(vtt), encoding="utf-8")


# ----------------------------------------------------------------------------- visuals
_shot_cache: dict[str, Image.Image] = {}
PAD = 600


def shot(name: str) -> Image.Image:
    """App capture padded with the app background so the camera can leave its edges."""
    if name not in _shot_cache:
        im = Image.open(SHOTS / f"{name}.png").convert("RGB")
        bg = Image.new("RGB", (im.width + 2 * PAD, im.height + 2 * PAD), APPBG)
        bg.paste(im, (PAD, PAD))
        _shot_cache[name] = bg
    return _shot_cache[name]


LOGO = Image.open(SRC / "assets" / "sa-monogram-1024.png").convert("RGBA")
LOGO = LOGO.crop(LOGO.getbbox())
_logo_cache: dict[int, Image.Image] = {}


def logo(h: int) -> Image.Image:
    if h not in _logo_cache:
        _logo_cache[h] = LOGO.resize((round(LOGO.width * h / LOGO.height), h), Image.LANCZOS)
    return _logo_cache[h]


# panel (screenshot viewport) geometry
PX, PY, PW, PH = 688, 168, 1136, 720
LX, LW = 96, 520  # left text column


@dataclass
class Cam:
    cx: float
    cy: float
    w: float


def cam_at(a: Cam, b: Cam, e: float) -> Cam:
    return Cam(lerp(a.cx, b.cx, e), lerp(a.cy, b.cy, e), lerp(a.w, b.w, e))


def draw_panel(img: Image.Image, name: str, cam: Cam, hl: list[tuple[tuple, float]]) -> None:
    """Screenshot viewport with highlight boxes given in screenshot pixels and opacity."""
    src = shot(name)
    h = cam.w * PH / PW
    x0, y0 = cam.cx - cam.w / 2 + PAD, cam.cy - h / 2 + PAD
    view = src.resize((PW, PH), Image.BICUBIC, box=(x0, y0, x0 + cam.w, y0 + h))
    if any(a > 0 for _, a in hl):
        ov = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
        od = ImageDraw.Draw(ov)
        k = PW / cam.w
        for (bx0, by0, bx1, by1), a in hl:
            if a <= 0:
                continue
            r = [(bx0 + PAD - x0) * k, (by0 + PAD - y0) * k, (bx1 + PAD - x0) * k, (by1 + PAD - y0) * k]
            od.rounded_rectangle(r, radius=10, outline=(*hexrgb(BRONZE), round(255 * a)), width=5)
        view = Image.alpha_composite(view.convert("RGBA"), ov).convert("RGB")
    img.paste(view, (PX, PY))
    ImageDraw.Draw(img).rectangle((PX - 1, PY - 1, PX + PW, PY + PH), outline=GRID, width=1)


def chrome(img: Image.Image, d: ImageDraw.ImageDraw) -> None:
    lg = logo(46)
    img.paste(lg, (LX, 52), lg)
    x = LX + lg.width + 18
    d.text((x, 50), "FlowForge SLP", font=sans_sb(23), fill=FOREST)
    tracked(d, (x, 82), "SIGNAL & STRUCTURE", mono(15), MUTED, 0.18)
    # synthetic-data chip
    label, f = "SYNTHETIC DATA", mono_m(16)
    wch = f.getlength(label) + 0.16 * 16 * (len(label) - 1) + 40
    d.rounded_rectangle((W - 96 - wch, 56, W - 96, 92), radius=18, outline=BRONZE, width=2)
    tracked(d, (W - 96 - wch / 2, 64), label, f, BRONZE, 0.16, anchor="m")


def kicker(d, t, t0, num, label, y=210):
    a = fade(t, t0)
    tracked(d, (LX, y), f"{num}  {label}", mono_m(18), mix(BRONZE, IVORY, a), 0.2)


def text_block(d, t, t0, xy, text, f, color, width, lh=1.22, rise=14):
    a = fade(t, t0, 0.5)
    if a <= 0:
        return xy[1]
    x, y = xy
    y += (1 - a) * rise
    for line in wrap(text, f, width):
        d.text((x, y), line, font=f, fill=mix(color, IVORY, a))
        y += f.size * lh
    return y


def stat(d, t, t0, x, y, value, label, color=FOREST, size=64, width=LW):
    a = fade(t, t0, 0.5)
    if a <= 0:
        return
    y += (1 - a) * 12
    d.text((x, y), value, font=serif(size), fill=mix(color, IVORY, a))
    yy = y + size * 1.08
    for line in wrap(label, sans(21), width):
        d.text((x, yy), line, font=sans(21), fill=mix(MUTED, IVORY, a))
        yy += 28


def caption(d: ImageDraw.ImageDraw, scenes: list[Scene], T: float) -> None:
    for s in scenes:
        for c in s.cues:
            if c.start - 0.05 <= T <= c.show_end:
                a = min(fade(T, c.start - 0.05, 0.12), 1 - fade(T, c.show_end - 0.12, 0.12))
                f = sans_m(36)
                lines = wrap(c.caption, f, 1500)
                y = 1012 - len(lines) * 46
                for ln in lines:
                    d.text((W / 2, y), ln, font=f, fill=mix(FOREST, IVORY, a), anchor="ma")
                    y += 46
                return


# ---- bar chart drawn from the study (findings scene and thumbnail)
ORDER = ["S0", "S3-K1", "S3-K2", "S3-K3", "S1", "S3-K5", "S3-K6", "S2"]


def bar_chart(d, f: Facts, box, grow: float, hl_s2: float, hl_k3: float) -> None:
    x0, y0, x1, y1 = box
    d.text((x0, y0), "Planned handling cost per day, by scenario", font=serif(32), fill=FOREST)
    d.text((x0, y0 + 46), "Fictitious currency units per day. Bars ordered by departments moved.",
           font=sans(19), fill=MUTED)
    top, bottom = y0 + 150, y1 - 92
    vmax = 760.0
    ys = lambda v: bottom - (bottom - top) * v / vmax  # noqa: E731
    for v in (0, 200, 400, 600):
        yy = ys(v)
        d.line((x0 + 56, yy, x1, yy), fill=GRID, width=1)
        d.text((x0 + 44, yy), f"{v}", font=mono(16), fill=MUTED, anchor="rm")
    n = len(ORDER)
    slot = (x1 - x0 - 70) / n
    bw = slot * 0.58
    base = f.sc.loc["S0", "handling_cost_per_day"]
    # baseline reference (drawn first, under the bars)
    yb = ys(base)
    for xx in range(int(x0 + 56), int(x1), 18):
        d.line((xx, yb, min(xx + 9, x1), yb), fill=MUTED, width=2)
    d.text((x1, yb - 8), "baseline", font=mono(16), fill=MUTED, anchor="rs")
    for i, s in enumerate(ORDER):
        v = f.sc.loc[s, "handling_cost_per_day"]
        g = ease((grow - i * 0.06) / 0.55)
        cx = x0 + 70 + slot * (i + 0.5)
        col = SAGE
        if s == "S2":
            col = mix(FOREST, SAGE, hl_s2)
        if s == "S3-K3":
            col = mix(BRONZE, SAGE, hl_k3)
        if g > 0:
            d.rectangle((cx - bw / 2, ys(v * g), cx + bw / 2, bottom), fill=col)
            lab, lf = f"{v:.0f}", mono_m(18)
            lw = lf.getlength(lab)
            d.rectangle((cx - lw / 2 - 5, ys(v * g) - 32, cx + lw / 2 + 5, ys(v * g) - 4), fill=APPBG)
            d.text((cx, ys(v * g) - 10), lab, font=lf, fill=mix(TEXT, IVORY, g), anchor="ms")
        d.text((cx, bottom + 14), s, font=mono_m(17), fill=TEXT, anchor="ma")
        moved = int(f.sc.loc[s, "relocated_departments"])
        d.text((cx, bottom + 40), f"{moved} moved", font=sans(16), fill=MUTED, anchor="ma")


# ----------------------------------------------------------------------------- scenes
def sc_problem(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "01", "THE PROBLEM")
    text_block(d, t, s.c(0), (LX, 262), "Material moves between departments daily.", sans(26), MUTED, LW, 1.35)
    text_block(d, t, s.c(0) + 1.2, (LX, 352), "Every trip costs time, distance and money.", sans(26), MUTED, LW, 1.35)
    y = text_block(d, t, s.c(1), (LX, 470), "Which departments should move,", serif(56), FOREST, LW, 1.12)
    text_block(d, t, s.c(1) + 0.25, (LX, y), "and would it pay back?", serif_i(56), BRONZE, LW, 1.12)
    e = ease(t / (s.end - s.start))
    draw_panel(img, "Plant_Overview", cam_at(Cam(880, 790, 1120), Cam(870, 760, 1030), e), [])


def sc_plant(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "02", "THE PLANT")
    text_block(d, t, 0.2, (LX, 262), "A synthetic plant, built to be tested.", serif(46), FOREST, LW, 1.12)
    xs = [LX, LX + 270]
    stat(d, t, s.c(1), xs[0], 420, f"{f.n_departments}", "departments", size=72, width=240)
    stat(d, t, s.c(1) + 0.2, xs[1], 420, f"{f.n_products}", "products", size=72, width=240)
    stat(d, t, s.c(1) + 0.4, xs[0], 580, f"{f.n_flows}", "material flows", size=72, width=240)
    stat(d, t, s.c(1) + 0.6, xs[1], 580, f"{f.n_transporters}", "shared vehicles", size=72, width=240)
    text_block(d, t, s.c(1) + 1.6, (LX, 752), "Distances are routed along corridors (Manhattan, centroid to access point).",
               sans(21), MUTED, LW, 1.35)
    e = ease((t - 0.3) / (s.c(1) + 1.0))
    cam = cam_at(Cam(870, 560, 1060), Cam(870, 725, 960), e)
    corridor = ((560, 688, 1215, 752), fade(t, s.c(1) + 1.6))
    draw_panel(img, "Plant_Overview", cam, [corridor])


METHOD = [
    ("01  PLAN", "Systematic layout planning", "From-to matrix and relationship chart built from routed flows.",
     "SLP_Analysis", (440, 395, 900, 880)),
    ("02  OPTIMIZE", "CRAFT and CP-SAT", "CRAFT finds a local optimum. CP-SAT proves the optimum of the stated model.",
     "Layout_Optimizer", (420, 820, 880, 1215)),
    ("03  SIMULATE", "SimPy, 30 replications", "Common random numbers, paired differences and 95% intervals.",
     "Simulation_Lab", (370, 560, 860, 960)),
]
_thumb_cache: dict[int, Image.Image] = {}


def sc_method(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "03", "METHOD")
    text_block(d, t, 0.2, (LX, 262), "Plan, optimize, then test under variability.", serif(46), FOREST, LW, 1.12)
    text_block(d, t, 0.5, (LX, 430),
               "One objective drives the search: planned handling cost per day, the flow times the "
               "cost per unit-metre times the routed distance.", sans(22), MUTED, LW, 1.4)
    cw, gap = (PW - 2 * 28) / 3, 28
    for i, (k, title, body, name, box) in enumerate(METHOD):
        a = fade(t, s.c(i) - 0.1, 0.55)
        if a <= 0:
            continue
        x = PX + i * (cw + gap)
        y = PY + (1 - a) * 22
        d.rectangle((x, y, x + cw, y + 610), fill=mix(APPBG, IVORY, a), outline=mix(GRID, IVORY, a))
        tracked(d, (x + 26, y + 28), k, mono_m(16), mix(BRONZE, IVORY, a), 0.18)
        yy = y + 64
        for ln in wrap(title, serif(32), cw - 52):
            d.text((x + 26, yy), ln, font=serif(32), fill=mix(FOREST, IVORY, a))
            yy += 38
        yy += 10
        for ln in wrap(body, sans(19), cw - 52):
            d.text((x + 26, yy), ln, font=sans(19), fill=mix(MUTED, IVORY, a))
            yy += 27
        if i not in _thumb_cache:
            im = Image.open(SHOTS / f"{name}.png").convert("RGB").crop(box)
            im = im.resize((int(cw - 44), round(im.height * (cw - 44) / im.width)), Image.LANCZOS)
            _thumb_cache[i] = im
        th = _thumb_cache[i]
        tx, ty = int(x + (cw - th.width) / 2), int(y + 262)
        if a >= 1:
            img.paste(th, (tx, ty))
        else:
            region = img.crop((tx, ty, tx + th.width, ty + th.height))
            img.paste(Image.blend(region, th, a), (tx, ty))


def sc_demo(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "04", "THE APP")
    text_block(d, t, 0.2, (LX, 262), "Seven pages, one reproducible study.", serif(46), FOREST, LW, 1.12)
    text_block(d, t, 0.5, (LX, 430),
               "Streamlit app on the committed study. The Layout Optimizer lists every scenario, "
               "its optimality claim and its cost against the baseline.", sans(22), MUTED, LW, 1.4)
    stat(d, t, s.c(0) + 1.6, LX, 640, "S3-K3", "selected point: best layout with at most three moves (owner decision)",
         color=BRONZE, size=64)
    e1 = ease((t - 0.2) / (s.c(0) + 1.4))
    cam = cam_at(Cam(845, 560, 1080), Cam(845, 1050, 1040), e1)
    star = ((1058, 1040, 1148, 1124), fade(t, s.c(0) + 2.0))
    bar = ((690, 998, 745, 1172), fade(t, s.c(0) + 2.4))
    draw_panel(img, "Layout_Optimizer", cam, [star, bar])


def sc_findings(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "05", "FINDINGS")
    red = lambda k: 100 * (1 - f.sc.loc[k, "relative_to_baseline"])  # noqa: E731
    stat(d, t, s.c(0) + 0.3, LX, 262, f"\u2212{red('S2'):.0f}%",
         f"global optimum (S2), {int(f.sc.loc['S2', 'relocated_departments'])} of 10 departments moved",
         color=FOREST, size=76)
    stat(d, t, s.c(1) + 0.2, LX, 452, f"\u2212{red('S3-K3'):.0f}%",
         f"three moves (S3-K3), {f.sc.loc['S3-K3', 'relocated_area_m2']:.0f} m\u00b2 relocated",
         color=BRONZE, size=76)
    stat(d, t, s.c(2) + 0.2, LX, 642, f"{f.fin.loc['S3-K3', 'payback_years']:.1f} years",
         f"simple payback of S3-K3, investment {f.fin.loc['S3-K3', 'investment']:,.0f} (fictitious prices, undiscounted)",
         color=FOREST, size=76)
    d.rectangle((PX, PY, PX + PW, PY + PH), fill=APPBG, outline=GRID)
    bar_chart(d, f, (PX + 40, PY + 36, PX + PW - 40, PY + PH - 10), grow=t / 1.6,
              hl_s2=fade(t, s.c(0) + 0.3), hl_k3=fade(t, s.c(1) + 0.2))


def sc_simulation(img, d, s: Scene, t, f: Facts):
    chrome(img, d)
    kicker(d, t, 0.1, "06", "SIMULATION CHECK")
    text_block(d, t, 0.2, (LX, 262), "Queues, not distance, set the lead time.", serif(46), FOREST, LW, 1.12)
    lo, hi = f.lead["mean"].min(), f.lead["mean"].max()
    stat(d, t, s.c(0) + 0.6, LX, 430, f"{lo:.1f} h",
         f"mean lead time in all {f.n_scenarios} layouts ({lo:.2f} to {hi:.2f} h, overlapping 95% intervals)",
         size=64)
    stat(d, t, s.c(1) + 0.1, LX, 640, f"\u2212{abs(f.transit_k3_min):.2f} min",
         "transit time per batch, S3-K3 vs baseline; the paired 95% interval excludes zero", color=BRONZE, size=64)
    e = ease((t - 0.2) / max(0.5, s.c(0) + 2.0))
    cam = cam_at(Cam(870, 2200, 1060), Cam(870, 2190, 1000), e)
    over = ((805, 2018, 982, 2296), fade(t, s.c(0) + 2.6))
    draw_panel(img, "Simulation_Lab", cam, [over])
    a = fade(t, s.c(0) + 3.0)
    if a > 0:
        loads = ", ".join(f"{k} {f.offered[k]:.2f}" for k in f.overloaded)
        d.text((PX, PY + PH + 14), f"Offered load above capacity: {loads}", font=mono(17), fill=mix(MUTED, IVORY, a))


def sc_close(img, d, s: Scene, t, f: Facts):
    a = fade(t, 0.15, 0.6)
    if a > 0:
        lg = logo(150).copy()
        lg.putalpha(lg.getchannel("A").point(lambda v: round(v * a)))
        img.paste(lg, (W // 2 - lg.width // 2, 210), lg)
    d.text((W / 2, 400), "FlowForge SLP", font=serif(104), fill=mix(FOREST, IVORY, a), anchor="ma")
    rw = 160 * ease((t - 0.4) / 0.6)
    if rw > 0:
        d.rectangle((W / 2 - rw / 2, 548, W / 2 + rw / 2, 552), fill=BRONZE)
    b = fade(t, s.c(0) + 0.6)
    tracked(d, (W / 2, 578), "SIGNAL & STRUCTURE", mono_m(28), mix(FOREST, IVORY, b), 0.3, anchor="m")
    d.text((W / 2, 640), "Industrial facility layout: SLP, CP-SAT optimization and discrete-event simulation",
           font=sans(24), fill=mix(MUTED, IVORY, b), anchor="ma")
    c = fade(t, s.c(1))
    d.text((W / 2, 724), "github.com/stephanyalves-eng/flowforge-slp   \u00b7   flowforge-slp.streamlit.app",
           font=mono(22), fill=mix(MUTED, IVORY, c), anchor="ma")
    d.text((W / 2, 770), "Synthetic data and fictitious prices. Results are planning estimates, not measured savings.",
           font=sans_m(22), fill=mix(BRONZE, IVORY, c), anchor="ma")


SCENES = {"problem": sc_problem, "plant": sc_plant, "method": sc_method, "demo": sc_demo,
          "findings": sc_findings, "simulation": sc_simulation, "close": sc_close}


def scene_frame(s: Scene, T: float, f: Facts) -> Image.Image:
    img = Image.new("RGB", (W, H), IVORY)
    d = ImageDraw.Draw(img)
    SCENES[s.id](img, d, s, T - s.start, f)
    return img


def frame(scenes: list[Scene], T: float, f: Facts, captions: bool) -> Image.Image:
    i = next((k for k, s in enumerate(scenes) if T < s.end), len(scenes) - 1)
    s = scenes[i]
    img = scene_frame(s, T, f)
    if i > 0 and T - s.start < XFADE:
        prev = scene_frame(scenes[i - 1], T, f)
        img = Image.blend(prev, img, ease((T - s.start) / XFADE))
    if captions:
        caption(ImageDraw.Draw(img), scenes, T)
    return img


# ----------------------------------------------------------------------------- outputs
def thumbnail(f: Facts) -> None:
    img = Image.new("RGB", (W, H), IVORY)
    d = ImageDraw.Draw(img)
    chrome(img, d)
    tracked(d, (LX, 222), "LAYOUT  ·  COST INTELLIGENCE", mono_m(20), BRONZE, 0.2)
    red = round(100 * (1 - f.sc.loc["S3-K3", "relative_to_baseline"]))
    y = 272
    for ln in ("Three moves,", f"{red}% lower", "handling cost"):
        d.text((LX, y), ln, font=serif(88), fill=BRONZE if "%" in ln else FOREST)
        y += 96
    d.text((LX, y + 34), "Planned cost on a synthetic plant.", font=sans(28), fill=MUTED)
    d.text((LX, y + 76), "SLP, CP-SAT and SimPy.", font=sans(28), fill=MUTED)
    d.text((LX, y + 118), f"Payback {f.fin.loc['S3-K3', 'payback_years']:.1f} years at fictitious prices.", font=sans(28), fill=MUTED)
    d.rectangle((PX, PY, PX + PW, PY + PH + 120), fill=APPBG, outline=GRID)
    bar_chart(d, f, (PX + 40, PY + 36, PX + PW - 40, PY + PH + 110), grow=9, hl_s2=1, hl_k3=1)
    img.save(OUT / f"{NAME}-thumbnail.png", optimize=True)


def render(scenes, total, f, captions, out: Path, audio: Path) -> None:
    n = int(round(total * FPS))
    tmp = out.with_suffix(".partial.mp4")
    cmd = [FF, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(audio),
           "-map", "0:v", "-map", "1:a",
           "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-profile:v", "high", "-level", "4.1",
           "-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709",
           "-pix_fmt", "yuv420p", "-g", str(FPS * 2), "-bf", "2",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                      "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-t", f"{n / FPS:.3f}", "-movflags", "+faststart", str(tmp)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert p.stdin
    for k in range(n):
        p.stdin.write(frame(scenes, k / FPS, f, captions).tobytes())
        if k % (FPS * 5) == 0:
            print(f"  {k / FPS:5.1f}s / {total:.1f}s", flush=True)
    p.stdin.close()
    if p.wait():
        sys.exit("ffmpeg failed")
    try:
        os.replace(tmp, out)
    except PermissionError:
        sys.exit(f"{out.name} is open in another program; close it and rename {tmp.name} to {out.name}.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft-voice", default="Microsoft Zira Desktop")
    ap.add_argument("--draft-rate", type=int, default=0)
    ap.add_argument("--elevenlabs-voice", help="generate missing clips with this ElevenLabs voice name")
    ap.add_argument("--elevenlabs-model", default="eleven_multilingual_v2")
    ap.add_argument("--stability", type=float, default=0.55)
    ap.add_argument("--similarity", type=float, default=0.7)
    ap.add_argument("--speed", type=float, default=1.12, help="ElevenLabs speaking speed (0.7 to 1.2)")
    ap.add_argument("--stills", action="store_true", help="write key frames to .cache/stills only")
    ap.add_argument("--no-captions", action="store_true", help="also render a version without burned-in captions")
    a = ap.parse_args()
    f = load_facts()
    check_narration(f)
    if a.elevenlabs_voice:
        elevenlabs_takes(a.elevenlabs_voice, a.elevenlabs_model, a.stability, a.similarity, a.speed)
    scenes, total, source = build_timeline(a.draft_voice, a.draft_rate)
    print(f"narration: {source}; duration {total:.2f} s")
    if a.stills:
        st = CACHE / "stills"
        st.mkdir(parents=True, exist_ok=True)
        for s in scenes:
            for k, T in enumerate((s.start + 0.2, (s.start + s.end) / 2, s.end - 0.1)):
                frame(scenes, T, f, True).save(st / f"{s.id}_{k}.png")
        thumbnail(f)
        return
    audio = write_narration(scenes, total)
    write_subtitles(scenes)
    thumbnail(f)
    render(scenes, total, f, True, OUT / f"{NAME}.mp4", audio)
    if a.no_captions:
        render(scenes, total, f, False, OUT / f"{NAME}-nocaptions.mp4", audio)
    (OUT / f"{NAME}.render.json").write_text(json.dumps(
        {"duration_s": round(total, 3), "fps": FPS, "size": [W, H], "narration": source,
         "cues": [{"id": c.id, "start": round(c.start, 3), "end": round(c.end, 3)} for s in scenes for c in s.cues]},
        indent=2), encoding="utf-8")
    print("done")


if __name__ == "__main__":
    main()
