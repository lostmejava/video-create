"""Tilted floating-UI showcase insert (4.0 s @ 60 fps = 240 frames, 1920x1080).

Learned from the reference clip 28-32 s: dark steel-blue gradient stage with diagonal light
shafts; the supplied UI screenshots are presented as large, slightly tilted /
perspective-skewed glass panels with soft drop shadows; the camera drifts slowly (pan /
push-in / gentle rotation) and the three pages switch with a depth push-rotate move.
No captions / logos (they are added in post later).

Usage:
  python make_ui_tilt.py --out ui_show_tilt     # 240 frames ui_show_0001..0240.png
  python make_ui_tilt.py --preview              # check frames -> ui_show_check/tilt_*.jpg
"""
import argparse
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1920, 1080
FPS = 60
DUR = 4.0
N = int(round(FPS * DUR))          # 240

PAGE_FILES = [
    os.path.join(HERE, "screen_ui_p1.jpg"),   # 界面1-1 光路切换
    os.path.join(HERE, "screen_ui_p2.jpg"),   # 界面3   IP 设置
    os.path.join(HERE, "screen_ui_p3.jpg"),   # 界面2   设备信息
]

BORDER_COL = (205, 226, 248)
T_BORDER = 5


def sstep(a, b, v):
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, k):
    return a + (b - a) * k


# ------------------------------------------------------------------ background stage
def _make_bg():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / (W - 1.0)
    v = yy / (H - 1.0)
    dark = np.array([4, 9, 22], dtype=np.float32) / 255.0
    mid = np.array([10, 30, 66], dtype=np.float32) / 255.0
    glow = np.exp(-0.5 * (((u - 0.82) / 0.45) ** 2 + ((v + 0.05) / 0.55) ** 2))
    f = np.clip(0.18 + 0.62 * (0.35 * u + 0.75 * (1 - v)) + 0.55 * glow, 0.0, 1.0)
    f = f * f * (3 - 2 * f)
    col = dark * (1 - f[..., None]) + mid * f[..., None]
    acc = np.exp(-0.5 * (((u - 0.88) / 0.35) ** 2 + ((v + 0.02) / 0.42) ** 2)) * 0.90
    col += acc[..., None] * (np.array([16, 66, 152], dtype=np.float32) / 255.0)
    acc2 = np.exp(-0.5 * (((u - 0.5) / 0.55) ** 2 + ((v - 0.98) / 0.30) ** 2)) * 0.55
    col += acc2[..., None] * (np.array([12, 84, 140], dtype=np.float32) / 255.0)

    # ---- tech line work (blueprint grid + circuit traces + HUD arcs), sharp + glow ----
    line = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(line)
    for gx in range(0, W + 1, 96):
        d.line([(gx, 0), (gx, H)], fill=(18, 54, 96) if gx % 480 else (34, 98, 168), width=1)
    for gy in range(0, H + 1, 96):
        d.line([(0, gy), (W, gy)], fill=(18, 54, 96) if gy % 480 else (34, 98, 168), width=1)
    rng = np.random.default_rng(23)
    for _ in range(28):
        x = int(rng.uniform(0, W))
        y = int(rng.uniform(0, H))
        if rng.random() < 0.55:
            y = int(rng.choice([rng.uniform(18, 170), rng.uniform(H - 170, H - 18)]))
        colr = (40, 128, 220) if rng.random() < 0.7 else (40, 190, 230)
        pts = [(x, y)]
        for _s in range(int(rng.integers(2, 5))):
            x2 = int(max(12, min(W - 12, x + rng.choice([-1, 1]) * rng.uniform(70, 240))))
            pts.append((x2, y))
            y2 = int(max(12, min(H - 12, y + rng.choice([-1, 1]) * rng.uniform(24, 96))))
            pts.append((x2, y2))
            x, y = x2, y2
        d.line(pts, fill=colr, width=2)
        for px, py in (pts[0], pts[-1]):
            d.ellipse([px - 6, py - 6, px + 6, py + 6], outline=(90, 210, 255), width=2)
            d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(120, 226, 255))
    for rx, ry, a0, a1, w in [(520, 140, 200, 340, 2), (650, 180, 20, 160, 2),
                              (790, 220, 215, 325, 3), (920, 260, 35, 145, 1)]:
        d.arc([960 - rx, 1020 - ry, 960 + rx, 1020 + ry], a0, a1, fill=(40, 150, 235), width=w)
    line_np = np.asarray(line, dtype=np.float32) / 255.0
    glow_np = np.asarray(line.filter(ImageFilter.GaussianBlur(7)), dtype=np.float32) / 255.0
    col = col + line_np * 0.45 + glow_np * 1.20

    # ---- particles / star dots ----
    stars = Image.new("RGB", (W, H), (0, 0, 0))
    ds = ImageDraw.Draw(stars)
    for _ in range(170):
        sx, sy = rng.uniform(0, W), rng.uniform(0, H)
        r = int(rng.choice([1, 1, 1, 2, 2, 3]))
        b = int(rng.uniform(70, 210))
        ds.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(int(b * 0.55), int(b * 0.85), b))
    stars_g = stars.filter(ImageFilter.GaussianBlur(1.2))
    col = col + np.asarray(stars, dtype=np.float32) / 255.0 * 0.70 + np.asarray(stars_g, dtype=np.float32) / 255.0 * 0.90

    # ---- diagonal light shafts ----
    ang = math.radians(118.0)
    s = u * math.cos(ang) + v * math.sin(ang)
    shafts = (0.62 * np.exp(-0.5 * ((s - 0.615) / 0.045) ** 2)
              + 0.42 * np.exp(-0.5 * ((s - 0.80) / 0.026) ** 2)
              + 0.30 * np.exp(-0.5 * ((s - 0.44) / 0.032) ** 2)
              + 0.20 * np.exp(-0.5 * ((s - 0.30) / 0.050) ** 2))
    shafts = shafts * np.clip(0.30 + 0.9 * (u * 0.8 + (1 - v) * 0.5), 0, 1) * 0.50
    shaft_col = np.array([120, 190, 255], dtype=np.float32) / 255.0
    col = col + shafts[..., None] * shaft_col[None, None, :]

    vig = 1.0 - 0.34 * ((np.abs(u - 0.5) * 2) ** 2.6 * 0.45 + (np.abs(v - 0.5) * 2) ** 2.4 * 0.65)
    col = col * np.clip(vig, 0.45, 1.0)[..., None]
    col = np.clip(col + (rng.standard_normal((H, W, 1)).astype(np.float32) * 0.008), 0.0, 1.0)
    return col.astype(np.float32)


BG_STATIC = _make_bg()


# ------------------------------------------------------------------ UI panel textures
def _make_panels():
    rgbs, masks = [], []
    for fp in PAGE_FILES:
        im = Image.open(fp).convert("RGB").resize((W, H), Image.LANCZOS)
        im = im.filter(ImageFilter.UnsharpMask(radius=2.0, percent=70, threshold=2))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, W - 1, H - 1], outline=BORDER_COL, width=T_BORDER)
        d.rectangle([T_BORDER, T_BORDER, W - 1 - T_BORDER, H - 1 - T_BORDER], outline=(24, 36, 56), width=2)
        rgbs.append(im)
        masks.append(Image.new("L", (W, H), 255))
    return rgbs, masks


PANELS_RGB, PANELS_MASK = _make_panels()


# ------------------------------------------------------------------ panel geometry / warp
def persp_coeffs(src_pts, dst_pts):
    A, b = [], []
    for (x, y), (u, v) in zip(dst_pts, src_pts):
        A.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y]); b.append(u)
        A.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y]); b.append(v)
    return tuple(np.linalg.solve(np.array(A, dtype=np.float64), np.array(b, dtype=np.float64)))


SRC_CORNERS = [(0, 0), (W, 0), (W, H), (0, H)]


def quad_corners(cx, cy, s, rot_deg, persp):
    """TL, TR, BR, BL of a screen panel of scale s, rotated by rot_deg, with a slight
    perspective skew (left edge slightly shorter than right edge)."""
    w, h = W * s, H * s
    pts = [(-w / 2, -h / 2 * (1 - persp)), (w / 2, -h / 2 * (1 + persp)),
           (w / 2, h / 2 * (1 + persp)), (-w / 2, h / 2 * (1 - persp))]
    a = math.radians(rot_deg)
    c, sn = math.cos(a), math.sin(a)
    return [(cx + x * c - y * sn, cy + x * sn + y * c) for x, y in pts]


def scene(t):
    """Draw order back -> front. Returns list of (page_idx, params)."""
    if t < 1.28:
        k = t / 1.28
        return [(0, dict(cx=lerp(992, 962, k), cy=lerp(532, 544, k), s=lerp(0.770, 0.800, k),
                         rot=lerp(-3.6, -2.2, k), persp=lerp(0.018, 0.034, k), bright=1.0))]
    if t < 1.70:
        e = sstep(1.28, 1.70, t)
        out = (0, dict(cx=lerp(962, -340, e), cy=lerp(544, 606, e), s=lerp(0.800, 0.745, e),
                       rot=lerp(-2.2, -11.5, e), persp=0.034, bright=lerp(1.0, 0.70, e)))
        inn = (1, dict(cx=lerp(2030, 955, e), cy=lerp(505, 536, e), s=lerp(0.930, 0.775, e),
                       rot=lerp(8.0, 2.6, e), persp=lerp(0.018, 0.030, e), bright=lerp(0.80, 1.0, e)))
        return [out, inn]
    if t < 2.66:
        k = (t - 1.70) / 0.96
        return [(1, dict(cx=lerp(955, 930, k), cy=lerp(536, 528, k), s=lerp(0.775, 0.800, k),
                         rot=lerp(2.6, 1.3, k), persp=lerp(0.030, 0.042, k), bright=1.0))]
    if t < 3.08:
        e = sstep(2.66, 3.08, t)
        out = (1, dict(cx=lerp(930, -360, e), cy=lerp(528, 598, e), s=lerp(0.800, 0.745, e),
                       rot=lerp(1.3, -10.8, e), persp=0.042, bright=lerp(1.0, 0.70, e)))
        inn = (2, dict(cx=lerp(2030, 950, e), cy=lerp(512, 544, e), s=lerp(0.930, 0.775, e),
                       rot=lerp(7.6, 2.5, e), persp=lerp(0.018, 0.030, e), bright=lerp(0.80, 1.0, e)))
        return [out, inn]
    k = (t - 3.08) / (DUR - 3.08)
    return [(2, dict(cx=lerp(950, 926, k), cy=lerp(544, 530, k), s=lerp(0.775, 0.810, k),
                     rot=lerp(2.5, 1.1, k), persp=lerp(0.030, 0.044, k), bright=1.0))]


def render(t):
    out = BG_STATIC.copy()
    for idx, pr in scene(t):
        corners = quad_corners(pr["cx"], pr["cy"], pr["s"], pr["rot"], pr["persp"])
        coeffs = persp_coeffs(SRC_CORNERS, corners)
        rgb = PANELS_RGB[idx].transform((W, H), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
        msk = PANELS_MASK[idx].transform((W, H), Image.PERSPECTIVE, coeffs, Image.BILINEAR)
        m = np.asarray(msk, dtype=np.float32) / 255.0
        ra = np.asarray(rgb, dtype=np.float32) / 255.0
        if pr["bright"] < 0.999:
            ra = ra * pr["bright"]
        # soft drop shadow (computed at 1/4 res, offset down-left)
        ms = Image.fromarray((m * 255.0 + 0.5).astype(np.uint8)).resize((W // 4, H // 4), Image.BILINEAR)
        ms = ms.filter(ImageFilter.GaussianBlur(6))
        ma = np.asarray(ms, dtype=np.float32) / 255.0
        ma = np.roll(ma, shift=(9, -7), axis=(0, 1))
        sh = np.asarray(Image.fromarray((np.clip(ma, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR),
                        dtype=np.float32) / 255.0
        out = out * (1.0 - 0.62 * sh[..., None])
        # composite panel
        out = out * (1.0 - m[..., None]) + ra * m[..., None]
    # subtle film grain per frame to keep gradients alive
    rng = np.random.default_rng(int(t * 1000) + 11)
    out = out + rng.standard_normal((H, W, 1)).astype(np.float32) * 0.006
    return np.clip(out, 0.0, 1.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "ui_show_tilt"))
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()
    chk = os.path.join(HERE, "ui_show_check")
    os.makedirs(chk, exist_ok=True)
    if args.preview:
        Image.fromarray((BG_STATIC * 255).astype(np.uint8)).save(os.path.join(chk, "tilt_bg.jpg"), quality=90)
        times = [0.05, 0.45, 1.00, 1.45, 1.55, 1.62, 2.10, 2.55, 2.85, 2.95, 3.40, 3.95]
        for i, t in enumerate(times):
            arr = render(t)
            Image.fromarray((arr * 255.0 + 0.5).astype(np.uint8)).save(
                os.path.join(chk, f"tilt_{i:02d}_{t:.2f}.jpg"), quality=90)
        print("preview done")
        return
    os.makedirs(args.out, exist_ok=True)
    for k in range(N):
        t = k / FPS
        arr = render(t)
        Image.fromarray((arr * 255.0 + 0.5).astype(np.uint8)).save(
            os.path.join(args.out, f"ui_show_{k + 1:04d}.png"), compress_level=1)
        if (k + 1) % 20 == 0:
            print("frame", k + 1, "/", N, flush=True)
    print("done", N)


if __name__ == "__main__":
    main()
