"""Build the FlowForge SLP demo videos from page shots + narration (run from docs/media/build)."""
import subprocess, pathlib, shutil
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

FF = imageio_ffmpeg.get_ffmpeg_exe()
ROOT = pathlib.Path(__file__).resolve().parents[1]
SHOTS, AUDIO, OUT = ROOT / "shots", ROOT / "audio" / "narration.mp3", ROOT / "video"
BUILD = ROOT / "build"
W, H, FPS = 1920, 1080, 30

def run(*a):
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error", *map(str, a)], check=True)

def srt_t(s):
    ms = round(s * 1000); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); sec, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{sec:02},{ms:03}"

def write_srt(path, cues):
    path.write_text("\n".join(f"{i}\n{srt_t(a)} --> {srt_t(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1)), encoding="utf-8")

def scene(shot, y0, y1, dur, out):
    d = f"{dur:.3f}"
    p = f"(t/{d})"
    y = f"{y0}+({y1}-{y0})*(3*pow({p},2)-2*pow({p},3))"
    run("-loop", 1, "-framerate", FPS, "-t", d, "-i", SHOTS / f"{shot}.png",
        "-vf", f"crop=1440:810:0:'{y}',scale={W}:{H}:flags=lanczos,format=yuv420p", "-r", FPS,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", out)

def endcard(path, lines):
    im = Image.new("RGB", (W, H), "#06402B"); d = ImageDraw.Draw(im)
    big = ImageFont.truetype("C:/Windows/Fonts/georgiab.ttf", 120)
    mid = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 40)
    d.text((W // 2, 330), "FlowForge SLP", font=big, fill="#FBF9F4", anchor="mm")
    d.rectangle((W // 2 - 90, 410, W // 2 + 90, 416), fill="#C27B3A")
    for i, (t, c) in enumerate(lines):
        d.text((W // 2, 520 + i * 70), t, font=mid, fill=c, anchor="mm")
    im.save(path)

def concat(parts, out):
    lst = BUILD / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts))
    run("-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", out)

STYLE = ("FontName=Arial,Fontsize=11,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00402B06,"
         "BackColour=&HB0402B06,BorderStyle=3,Outline=2,Shadow=0,MarginV=16,Alignment=2")

def burn(src, srt, audio, out, total):
    args = ["-i", src]
    if audio:
        args += ["-i", audio]
    vf = f"subtitles={srt.name}:original_size={W}x{H}:force_style='{STYLE}'"
    maps = ["-map", "0:v"] + (["-map", "1:a", "-af", f"apad=whole_dur={total}", "-c:a", "aac", "-b:a", "192k"] if audio else ["-an"])
    run(*args, "-vf", vf, *maps, "-t", f"{total}", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out)

LINKS = [("github.com/stephanyalves-eng/flowforge-slp", "#8FAF9E"),
         ("flowforge-slp.streamlit.app", "#8FAF9E"),
         ("SYNTHETIC (fictitious) data", "#C27B3A")]

def long_video():
    bounds = [0, 13.6, 25.58, 33.5, 49.56, 62.92, 79.39]
    plan = [("Home", 0, 450), ("Plant_Overview", 150, 1100), ("SLP_Analysis", 100, 800),
            ("Layout_Optimizer", 150, 1500), ("Simulation_Lab", 100, 1500), ("Scenario_Comparison", 100, 1500)]
    parts = []
    for i, (shot, a, b) in enumerate(plan):
        p = BUILD / f"L{i}.mp4"; scene(shot, a, b, bounds[i + 1] - bounds[i], p); parts.append(p)
    endcard(BUILD / "end.png", LINKS)
    p = BUILD / "Lend.mp4"
    run("-loop", 1, "-framerate", FPS, "-t", 3.0, "-i", BUILD / "end.png", "-vf", "format=yuv420p", "-r", FPS,
        "-c:v", "libx264", "-crf", "18", p); parts.append(p)
    raw = BUILD / "long_raw.mp4"; concat(parts, raw)
    cues = [(0.0, 4.39, "FlowForge SLP is an open lab for factory layout planning."),
            (5.18, 13.23, "It joins systematic layout planning, mathematical optimization\nand discrete event simulation, all running on synthetic data."),
            (14.01, 20.28, "It starts with the plant: ten departments, forty-seven material flows,\nand a baseline layout."),
            (21.04, 25.16, "Every distance is routed through the corridors,\nnot drawn as a straight line."),
            (26.00, 33.14, "The SLP analysis turns those flows into a relationship chart,\nso you can see which departments should sit close together."),
            (33.85, 37.05, "The layout optimizer then searches for better arrangements."),
            (37.62, 43.74, "CRAFT finds a local improvement, and a CP-SAT model\nfinds the proven optimum for the stated model."),
            (44.25, 49.19, "Moving just three departments cuts the planned\nhandling cost by thirty-five percent."),
            (49.94, 56.05, "Then the simulation lab tests each layout with thirty\nindependent replications and confidence intervals."),
            (56.67, 62.56, "Lead time stays the same, because queues dominate,\nbut transit time per batch drops measurably."),
            (63.28, 68.06, "The scenario comparison puts cost, distance\nand payback side by side."),
            (68.64, 73.72, "With fictitious prices, the selected layout\npays back in about two point three years."),
            (74.35, 79.39, "FlowForge SLP is open source on GitHub. All data is synthetic.")]
    srt = BUILD / "long.srt"; write_srt(srt, cues)
    burn(raw, srt, AUDIO, OUT / "flowforge-slp-demo-long.mp4", 82.39)
    shutil.copy(srt, OUT / "flowforge-slp-demo-long.en.srt")

def short_video():
    plan = [("Home", 0, 300, "FlowForge SLP: a factory layout lab"),
            ("Plant_Overview", 150, 700, "10 departments, 47 flows, corridor-routed distances"),
            ("SLP_Analysis", 100, 600, "SLP analysis: who should sit close together?"),
            ("Layout_Optimizer", 150, 1500, "CRAFT + CP-SAT: planned handling cost -35%"),
            ("Simulation_Lab", 100, 1000, "30 replications with confidence intervals"),
            ("Scenario_Comparison", 100, 1000, "Payback in about 2.3 years (fictitious prices)")]
    parts, cues = [], []
    for i, (shot, a, b, cap) in enumerate(plan):
        p = BUILD / f"S{i}.mp4"; scene(shot, a, b, 4.5, p); parts.append(p); cues.append((i * 4.5 + 0.2, i * 4.5 + 4.3, cap))
    endcard(BUILD / "end_s.png", LINKS[:1] + LINKS[2:])
    p = BUILD / "Send.mp4"
    run("-loop", 1, "-framerate", FPS, "-t", 3.0, "-i", BUILD / "end_s.png", "-vf", "format=yuv420p", "-r", FPS, "-c:v", "libx264", "-crf", "18", p)
    parts.append(p)
    raw = BUILD / "short_raw.mp4"; concat(parts, raw)
    srt = BUILD / "short.srt"; write_srt(srt, cues)
    burn(raw, srt, None, OUT / "flowforge-slp-demo-30s.mp4", 30.0)
    shutil.copy(srt, OUT / "flowforge-slp-demo-30s.en.srt")

if __name__ == "__main__":
    import os; os.chdir(BUILD)
    long_video(); short_video()
