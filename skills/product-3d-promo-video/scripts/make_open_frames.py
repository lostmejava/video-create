"""Opening shot v2 (4.5 s @ 60 fps): front overview on the supplied tech-background composite.

Upgraded from the 2.0 s v1:
  - fade in from pure black at the start (opening reveal)
  - slow push-in (digital zoom 1.00 -> 1.085 around frame centre)
  - product screen now plays the boot animation: black glass reflection -> backlight -> NOXCOM logo
    (sampled from the 60 ui_boot frames, no separate boot shot needed any more)
  - original dynamics kept: rotating ring energy arcs + breathing glow + expanding ripple pulses
    + one diagonal light beam sweeping across the product only

Usage:
  python make_open_frames.py            # 270 frames -> ui_open/open_0001..0270.png + out_meta
  python make_open_frames.py --preview  # selected check frames -> ui_open/preview_*.jpg
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "open_bg.png")
OUT = os.path.join(HERE, "ui_open")
BOOT_DIR = os.path.join(HERE, "ui_boot")
W, H = 1920, 1080
FPS, DUR = 60, 4.5
N = int(round(FPS * DUR))

PREVIEW = "--preview" in sys.argv

# ------------------------------------------------------------------ timing
FADE0, FADE1 = 0.00, 0.85          # black -> full picture (starts fading right from frame 1)
ZOOM_END = 1.085                   # slow push-in
BEAM_T0, BEAM_T1 = 0.80, 3.40      # diagonal beam sweep window (s)
SBOOT_T0, SBOOT_T1 = 0.55, 4.50    # boot animation window on the product screen (s)

# ------------------------------------------------------------------ base image
base = np.asarray(Image.open(SRC).convert("RGB").resize((W, H), Image.LANCZOS)).astype(np.float32) / 255.0

# product screen region (same rect used for the v1 UI swap)
SX0, SY0, SX1, SY1 = 735, 523, 941, 641
SW, SH = SX1 - SX0, SY1 - SY0
_f = 2
_fe = np.ones((SH, SW), dtype=np.float32)
_ramp = np.linspace(0.0, 1.0, _f, dtype=np.float32)
_fe[:_f, :] *= _ramp[:, None]; _fe[-_f:, :] *= _ramp[::-1][:, None]
_fe[:, :_f] *= _ramp[None, :]; _fe[:, -_f:] *= _ramp[None, ::-1]
_fe3 = _fe[..., None]
base_screen_orig = base[SY0:SY1, SX0:SX1].copy()

# boot animation frames resampled to the screen rect (cached)
CACHE = os.path.join(OUT, "boot_small.npy")
if os.path.exists(CACHE):
    boot_stack = np.load(CACHE).astype(np.float32) / 255.0
else:
    frames = []
    for n in range(1, 61):
        im = Image.open(os.path.join(BOOT_DIR, f"ui_boot_{n:04d}.png")).convert("RGB").resize((SW, SH), Image.LANCZOS)
        frames.append(np.asarray(im, dtype=np.uint8))
    arr = np.stack(frames, axis=0)
    np.save(CACHE, arr)
    boot_stack = arr.astype(np.float32) / 255.0
print("boot_stack", boot_stack.shape, flush=True)

R, G, B = base[..., 0], base[..., 1], base[..., 2]
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)


def sstep(e0, e1, v):
    t = np.clip((v - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _rbox(x0, x1, y0, y1, r):
    qx = np.abs(xx - (x0 + x1) * 0.5) - ((x1 - x0) * 0.5 - r)
    qy = np.abs(yy - (y0 + y1) * 0.5) - ((y1 - y0) * 0.5 - r)
    return -(np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0)) + np.minimum(np.maximum(qx, qy), 0.0) - r)


# ---- static masks (unchanged geometry from v1) ----
bw = np.clip((B - 0.30) / 0.25, 0.0, 1.0) * np.clip((B - 1.18 * R) / 0.22, 0.0, 1.0)
floor_m = sstep(560.0, 625.0, yy)
box_x = sstep(608.0, 632.0, xx) * (1.0 - sstep(1298.0, 1322.0, xx))
box_y = 1.0 - sstep(796.0, 812.0, yy)
excl = 1.0 - box_x * box_y
ring_w = bw * floor_m * excl
ring_layer = base * ring_w[..., None]
flo = floor_m * excl

_sd = np.maximum.reduce([
    _rbox(628.0, 1302.0, 437.0, 786.0, 26.0),
    _rbox(698.0, 822.0, 408.0, 452.0, 12.0),
    _rbox(1115.0, 1227.0, 406.0, 452.0, 12.0),
])
prod_m = sstep(-2.0, 14.0, _sd)

CX, CY, RX, RY = 960.0, 786.0, 787.0, 82.0
rho = np.sqrt(((xx - CX) / RX) ** 2 + ((yy - CY) / RY) ** 2)
theta = np.arctan2((yy - CY) / RY, (xx - CX) / RX)

PHI = math.radians(58.0)
BEAM_U = xx * math.sin(PHI) + yy * math.cos(PHI)
U_MIN, U_MAX = 660.0, 1640.0
SIG = 62.0
BEAM_COL = np.array([0.82, 0.92, 1.00], dtype=np.float32)
RIPPLE_COL = np.array([0.12, 0.42, 0.95], dtype=np.float32)


def boot_screen(t):
    u = float(np.clip((t - SBOOT_T0) / (SBOOT_T1 - SBOOT_T0), 0.0, 1.0))
    idx = u * 59.0                     # frame 1 .. 60
    i0 = int(math.floor(idx))
    i1 = min(i0 + 1, 59)
    w = idx - i0
    return boot_stack[i0] * (1.0 - w) + boot_stack[i1] * w


def frame_at(t):
    # --- product screen: boot animation (black glass sheen -> logo) ---
    out = base
    scr = boot_screen(t)
    reg = base_screen_orig
    out_slice = scr * _fe3 + reg * (1.0 - _fe3)

    # --- 1) rotating energy arcs + breathing pulse on the ring layer ---
    pr = t / 2.0                       # same angular speed as v1 (2 s loop)
    arc = (0.5 + 0.5 * np.cos(3.0 * theta - 2.0 * math.pi * pr * 3.0)) ** 4
    pulse = 0.5 - 0.5 * math.cos(2.0 * math.pi * pr)
    g = 0.84 + 0.18 * pulse + 0.85 * arc
    out = out + ring_layer * (g - 1.0)[..., None]

    # --- 2) expanding ripple pulses (two staggered waves) ---
    for k in (0.0, 0.5):
        q = (pr + k) % 1.0
        r = 0.22 + 1.42 * q
        amp = math.sin(math.pi * q) ** 1.4
        band = np.exp(-((rho - r) ** 2) / (2.0 * 0.026 ** 2))
        out += band[..., None] * RIPPLE_COL * (0.42 * amp) * flo[..., None]

    # --- 3) diagonal light beam sweeping across the product only ---
    te = float(np.clip((t - BEAM_T0) / (BEAM_T1 - BEAM_T0), 0.0, 1.0))
    te = te * te * (3 - 2 * te)
    u0 = U_MIN + (U_MAX - U_MIN) * te
    band = np.exp(-0.5 * ((BEAM_U - u0) / SIG) ** 2)
    core = np.exp(-0.5 * ((BEAM_U - u0) / (SIG * 0.36)) ** 2)
    env = math.sin(math.pi * te) ** 0.6 if 0.0 < te < 1.0 else 0.0
    sweep = (0.34 * band + 0.20 * core) * env * prod_m
    out += sweep[..., None] * BEAM_COL

    out[SY0:SY1, SX0:SX1] = out_slice

    img = Image.fromarray((np.clip(out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))

    # --- slow push-in (centre zoom, crop from the 1920x1080 canvas) ---
    ez = float(sstep(0.0, DUR, t))
    s = 1.0 + (ZOOM_END - 1.0) * ez
    hw, hh = W / (2.0 * s), H / (2.0 * s)
    if s > 1.0:
        img = img.resize((W, H), Image.LANCZOS, box=(W / 2 - hw, H / 2 - hh, W / 2 + hw, H / 2 + hh))

    # --- fade in from black ---
    fd = float(sstep(FADE0, FADE1, t))
    if fd < 0.999:
        lut = [int((v * fd) + 0.5) for v in range(256)] * 3
        img = img.point(lut)
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    if PREVIEW:
        for i, t in enumerate([0.0, 0.3, 0.7, 1.1, 1.6, 2.2, 2.9, 3.6, 4.4]):
            im = frame_at(t)
            im.save(os.path.join(OUT, f"preview_{i:02d}.jpg"), quality=90)
            print("preview", i, t, flush=True)
        return
    for i in range(N):
        t = i / FPS
        im = frame_at(t)
        im.save(os.path.join(OUT, f"open_{i + 1:04d}.png"), compress_level=1)
        if i % 30 == 0:
            print("frame", i + 1, "/", N, flush=True)
    print("done", N, DUR, FPS)


if __name__ == "__main__":
    main()
