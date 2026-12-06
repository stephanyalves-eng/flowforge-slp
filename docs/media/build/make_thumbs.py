import pathlib, subprocess
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont, ImageFilter
ROOT = pathlib.Path(__file__).resolve().parents[1]
FF = imageio_ffmpeg.get_ffmpeg_exe()
G, CREAM, SAGE, COPPER = "#06402B", "#FBF9F4", "#8FAF9E", "#C27B3A"
F = "C:/Windows/Fonts/"
SIZES = {"devto": (1000, 420), "kaggle": (1280, 720), "peerlist": (1200, 630),
         "huggingface": (1200, 630), "medium": (1400, 788), "linkedin": (1200, 627)}

def rounded(im, r):
    m = Image.new("L", im.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, *im.size), r, fill=255)
    out = im.convert("RGBA"); out.putalpha(m); return out

def thumb(name, W, H):
    s = H / 630  # scale relative to a 1200x630 layout
    im = Image.new("RGB", (W, H), G); d = ImageDraw.Draw(im)
    shot = Image.open(ROOT / "shots" / "Layout_Optimizer.png").convert("RGB").crop((320, 830, 1400, 1450))
    cw = int(W * 0.50); ch = int(cw * shot.height / shot.width)
    if ch > H * 0.78: ch = int(H * 0.78); cw = int(ch * shot.width / shot.height)
    card = rounded(shot.resize((cw, ch), Image.LANCZOS), int(18 * s))
    x, y = W - cw - int(48 * s), (H - ch) // 2
    sh = Image.new("RGBA", (cw + 60, ch + 60), (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle((30, 40, cw + 30, ch + 40), int(18 * s), fill=(0, 0, 0, 110))
    im.paste(sh.filter(ImageFilter.GaussianBlur(14)), (x - 30, y - 30), sh.filter(ImageFilter.GaussianBlur(14)))
    im.paste(card, (x, y), card)
    left = int(56 * s); tw = x - left - int(30 * s)
    title = ImageFont.truetype(F + "georgiab.ttf", int(78 * s))
    sub = ImageFont.truetype(F + "georgia.ttf", int(30 * s))
    mono = ImageFont.truetype(F + "consola.ttf", int(21 * s))
    d.text((left, int(110 * s)), "FlowForge", font=title, fill=CREAM)
    d.text((left, int(110 * s) + int(84 * s)), "SLP", font=title, fill=COPPER)
    d.rectangle((left, int(300 * s), left + int(90 * s), int(300 * s) + int(5 * s)), fill=COPPER)
    # wrap subtitle
    words, lines, line = "Factory layout optimization and simulation lab".split(), [], ""
    for w in words:
        t = (line + " " + w).strip()
        if d.textlength(t, font=sub) <= tw: line = t
        else: lines.append(line); line = w
    lines.append(line)
    for i, l in enumerate(lines): d.text((left, int(330 * s) + i * int(40 * s)), l, font=sub, fill=CREAM)
    d.text((left, int(330 * s) + len(lines) * int(40 * s) + int(18 * s)), "SLP  |  CP-SAT  |  SimPy", font=mono, fill=SAGE)
    badge = "SYNTHETIC DATA"; bw = d.textlength(badge, font=mono) + int(32 * s)
    by = H - int(62 * s)
    d.rounded_rectangle((left, by, left + bw, by + int(34 * s)), int(17 * s), outline=SAGE, width=2)
    d.text((left + bw / 2, by + int(17 * s)), badge, font=mono, fill=SAGE, anchor="mm")
    out = ROOT / "thumbnails" / f"flowforge-slp-{name}-{W}x{H}.png"; im.save(out, optimize=True); return out

for n, (w, h) in SIZES.items(): print(thumb(n, w, h))

# GIFs from the 30 s video
V = ROOT / "video" / "flowforge-slp-demo-30s.mp4"
def gif(out, ss, t, w, fps):
    pal = ROOT / "build" / "pal.png"
    flt = f"fps={fps},scale={w}:-1:flags=lanczos"
    subprocess.run([FF, "-y", "-loglevel", "error", "-ss", str(ss), "-t", str(t), "-i", str(V), "-vf", flt + ",palettegen=max_colors=128", str(pal)], check=True)
    subprocess.run([FF, "-y", "-loglevel", "error", "-ss", str(ss), "-t", str(t), "-i", str(V), "-i", str(pal), "-lavfi", flt + "[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4", str(out)], check=True)
G_ = ROOT / "gif"
gif(G_ / "flowforge-slp-demo.gif", 0, 27, 640, 10)
for i, (n, ss) in enumerate([("layout-optimizer", 13.5), ("simulation-lab", 18.0), ("scenario-comparison", 22.5)]):
    gif(G_ / f"flowforge-slp-{n}.gif", ss, 4.5, 720, 12)
