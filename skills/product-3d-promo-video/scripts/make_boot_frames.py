"""Generate boot-screen frames: black -> logo fades in on a dark backlit panel.

Output: ui_boot/ui_boot_0001.png .. 0060.png  (3240x1830, 24 fps => 2.5 s)
Layout matches the SCREEN_UI quad aspect (108 mm x 61 mm), same as ui_anim.mp4.
"""
import math
import os
from PIL import Image, ImageChops, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "ui_boot")
os.makedirs(OUT_DIR, exist_ok=True)

W, H = 3240, 1830
N = 60

# ---- background: dark bluish backlit panel with soft centre glow + vignette ----
rad = Image.radial_gradient("L").resize((W, H), Image.LANCZOS)  # black centre -> white edge
# radial gradient is 256x256 with left-top? resize handles it; invert so centre is bright
rad = ImageChops.invert(rad)
# smooth contrast: centre 1.0 -> edge 0.35
lut = [int(255 * (0.35 + 0.65 * ((v / 255.0) ** 1.6))) for v in range(256)]
rad = rad.point(lut)
bg_center = (13, 17, 26)
bg_edge = (4, 6, 10)
bg_full = Image.merge(
    "RGB",
    tuple(
        rad.point(lambda v, lo=bg_edge[ch], hi=bg_center[ch]: int(lo + (hi - lo) * v / 255))
        for ch in range(3)
    ),
)

# ---- logo ----
logo = Image.open(os.path.join(HERE, "logo.png")).convert("RGBA")
bbox = logo.getchannel("A").getbbox()
logo = logo.crop(bbox)
lh = 1030  # logo height on the 1830 px tall screen (~56 %)
lw = round(logo.width * lh / logo.height)
logo = logo.resize((lw, lh), Image.LANCZOS)
cx, cy = W // 2, H // 2 - 6
mask = Image.new("L", (W, H), 0)
mask.paste(logo.getchannel("A"), (cx - lw // 2, cy - lh // 2))
# premultiplied white logo layer (cool white)
LOGO_COL = (236, 242, 250)
logo_layer = Image.merge(
    "RGB",
    (
        mask.point(lambda v: int(v * LOGO_COL[0] / 255)),
        mask.point(lambda v: int(v * LOGO_COL[1] / 255)),
        mask.point(lambda v: int(v * LOGO_COL[2] / 255)),
    ),
)

# ---- glow: wide + tight bloom of the logo ----
glow_wide = mask.filter(ImageFilter.GaussianBlur(70))
glow_tight = mask.filter(ImageFilter.GaussianBlur(18))
glow = ImageChops.add(glow_wide.point(lambda v: int(v * 0.34)), glow_tight.point(lambda v: int(v * 0.22)))
GLOW_COL = (150, 190, 255)
glow_layer = Image.merge(
    "RGB",
    (
        glow.point(lambda v: int(v * GLOW_COL[0] / 255)),
        glow.point(lambda v: int(v * GLOW_COL[1] / 255)),
        glow.point(lambda v: int(v * GLOW_COL[2] / 255)),
    ),
)



# ---- glass sheen: diagonal highlight on the top-left of the black screen (UNI-T-style), static ----
LW, LH = 540, 306
sheen_lo = Image.new("L", (LW, LH))
sp = sheen_lo.load()
for y in range(LH):
    Y = y / (LH - 1)
    xl = 0.60 - 0.55 * Y            # diagonal edge: top at 60% width -> bottom at 5% width
    gy = 1.0 - 0.55 * Y             # fade towards the bottom
    for x in range(LW):
        X = x / (LW - 1)
        d = (xl - X) / 0.05         # soft edge ~5% of width
        e = 0.0 if d <= 0 else (1.0 if d >= 1 else d * d * (3 - 2 * d))
        if e <= 0:
            v = 2.0
        else:
            gx = 0.50 + 0.50 * (1.0 - min(1.0, X / max(xl, 1e-3)))
            v = 2.0 + e * gy * gx * 60.0
        sp[x, y] = int(max(0, min(255, v)))
sheen_l = sheen_lo.resize((W, H), Image.LANCZOS)
sheen_layer = Image.merge(
    "RGB",
    (
        sheen_l.point(lambda v: min(255, int(v * 0.95))),
        sheen_l.point(lambda v: min(255, int(v * 0.98))),
        sheen_l.point(lambda v: min(255, int(v * 1.06))),
    ),
)

def smooth(a, b, x):
    if x <= a:
        return 0.0
    if x >= b:
        return 1.0
    t = (x - a) / (b - a)
    return t * t * (3 - 2 * t)


black = Image.new("RGB", (W, H), (0, 0, 0))
for i in range(N):
    f = i + 1  # 1-based frame number 1..60
    bl = smooth(4, 26, f)           # backlight: 0.17 s -> 1.08 s
    la = smooth(8, 36, f)           # logo fade-in: 0.33 s -> 1.5 s
    gl = smooth(10, 42, f)          # glow slightly later
    if f > 40:                       # gentle breathing after power-on
        gl *= 1.0 + 0.10 * math.sin(2 * math.pi * (f - 40) / 34.0)
    img = sheen_layer.copy()        # glass reflection stays on even while the screen is black
    if la > 0 or bl > 0:
        img = ImageChops.add(img, ImageChops.multiply(bg_full, Image.new("RGB", (W, H), (round(255 * bl),) * 3)))
        img = ImageChops.add(img, ImageChops.multiply(logo_layer, Image.new("RGB", (W, H), (round(255 * min(1.0, la)),) * 3)))
        img = ImageChops.add(img, ImageChops.multiply(glow_layer, Image.new("RGB", (W, H), (round(255 * min(1.25, gl)),) * 3)))
    img.save(os.path.join(OUT_DIR, "ui_boot_%04d.png" % f), compress_level=4)
    if f in (1, 12, 20, 28, 36, 48, 60):
        img.resize((960, 542), Image.LANCZOS).save(os.path.join(OUT_DIR, "preview_%04d.jpg" % f), quality=90)
print("done", N, "frames at", OUT_DIR, "logo", lw, lh)
