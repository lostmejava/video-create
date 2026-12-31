"""Ending still front preview (3.5 s @ 60 fps = 210 frames, 1920x1080) with seamless dissolve from the orbit.

Uses ONE 4K transparent render (front_end.py still, 3840x2160) downscaled -> supersampled,
very sharp even at 42% frame width. The clip starts exactly on the last orbit frame and
dissolves / settles into the blue tech stage:
  t 0.00-0.05  identical to orbit last frame (seamless hand-off)
  t 0.00-1.05  cross-dissolve orbit plate -> blue tech stage (background gradually appears)
  t 0.00-1.35  product pose eases from orbit pose (w=1082, base y=947) to preview pose
               (w=820, base y=748, centred)
  t 1.35-3.50  calm static preview with a tiny push
Stage dressing: contact shadow + glossy reflection + blue back halo + cool grade + screen bloom.

Usage:
  python make_end_comp.py --still end_check/end_still.png --orbit end_check/orbit_last.png
         --bg end_bg_1080.png --out ui_end_show [--preview]
"""
import argparse
import math
import os

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1920, 1080
FPS = 60
DUR = 3.5
N = int(round(FPS * DUR))          # 210

PW0 = 820.0                        # preview product width (px)
BASE0 = 748.0                      # preview product bottom y
CX0 = 960.0
ORB_W, ORB_BASE, ORB_CX = 1082.0, 947.0, 960.0   # product pose on the last orbit frame

T_DIS_0, T_DIS_1 = 0.08, 0.85      # dissolve window (s): background fades in around the product
T_POSE_1 = 1.85                    # pose settle ends (s): product pulls back to preview pose after dissolve
PUSH = 0.015                       # tiny final push (1.5 %)


def sstep(a, b, v):
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, k):
    return a + (b - a) * k


def u8(arr):
    return Image.fromarray(np.clip(arr * 255.0 + 0.5, 0, 255).astype(np.uint8))


def blur_f(mask, radius):
    return np.asarray(u8(mask).filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32) / 255.0


# diagonal light sweep on the product only (same look as opening 0-4s beam)
BEAM_T0, BEAM_T1 = 0.95, 3.30          # sweep window inside the 3.5 s ending
import math as _m
PHI = _m.radians(58.0)
_BY, _BX = np.mgrid[0:H, 0:W].astype(np.float32)
BEAM_U = _BX * _m.sin(PHI) + _BY * _m.cos(PHI)
U_MIN, U_MAX, SIG = 640.0, 1620.0, 62.0
BEAM_COL = np.array([0.82, 0.92, 1.00], dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--still", default=os.path.join(HERE, "end_check", "end_still.png"))
    ap.add_argument("--orbit", default=os.path.join(HERE, "end_check", "orbit_last.png"))
    ap.add_argument("--bg", default=os.path.join(HERE, "end_bg_1080.png"))
    ap.add_argument("--out", default=os.path.join(HERE, "ui_end_show"))
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    # 4K still -> premultiplied RGB + alpha (8-bit PIL for fast LANCZOS resampling)
    st = np.asarray(Image.open(args.still).convert("RGBA"), dtype=np.float32) / 255.0
    SA = st[..., 3]
    SP = st[..., :3] * SA[..., None]
    ys, xs = np.where(SA > 0.04)
    X0, X1, Y0, Y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    BB_W = float(X1 - X0)
    BB_H = float(Y1 - Y0)
    BB_MID = (X0 + X1) / 2.0
    SW4, SH4 = 3840.0, 2160.0
    prem_img = u8(SP)
    alpha_img = u8(SA)

    O_plate = np.asarray(Image.open(args.orbit).convert("RGB").resize((W, H), Image.LANCZOS),
                         dtype=np.float32) / 255.0
    bg_pil = Image.open(args.bg).convert("RGB").resize((W, H), Image.LANCZOS)

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    halo_col = np.array([0.10, 0.30, 0.66], dtype=np.float32)
    tint = np.array([0.95, 0.99, 1.07], dtype=np.float32)
    lift = np.array([0.004, 0.012, 0.030], dtype=np.float32)

    def stage(t, width, base_y, cx):
        # background slow push
        zb = 1.0 + 0.020 * sstep(0.0, 1.0, t / DUR)
        hw, hh = W / (2 * zb), H / (2 * zb)
        out = np.asarray(bg_pil.resize((W, H), Image.LANCZOS,
                                       box=(W / 2 - hw, H / 2 - hh, W / 2 + hw, H / 2 + hh)),
                         dtype=np.float32) / 255.0

        # scale the 4K still so the product width becomes `width`
        sf = width / BB_W
        cw, ch = max(8, int(round(SW4 * sf))), max(8, int(round(SH4 * sf)))
        prem_s = np.asarray(prem_img.resize((cw, ch), Image.LANCZOS), dtype=np.float32) / 255.0
        al_s = np.asarray(alpha_img.resize((cw, ch), Image.LANCZOS), dtype=np.float32) / 255.0
        px = int(round(cx - BB_MID * cw / SW4))
        py = int(round(base_y - Y1 * ch / SH4))
        pw_vis = BB_W * cw / SW4
        ysb = np.where(al_s > 0.03)
        if len(ysb[0]) == 0:
            return out
        x0b, x1b = int(ysb[1].min()), int(ysb[1].max())
        y0b, y1b = int(ysb[0].min()), int(ysb[0].max())
        cxp_local = (x0b + x1b) / 2.0

        # blue halo behind product
        mc = np.zeros((H, W), dtype=np.float32)
        sy0, sy1 = max(0, py), min(H, py + ch)
        sx0, sx1 = max(0, px), min(W, px + cw)
        if sy1 > sy0 and sx1 > sx0:
            mc[sy0:sy1, sx0:sx1] = al_s[sy0 - py:sy1 - py, sx0 - px:sx1 - px]
        glow = blur_f(mc, 55) * (1.35 + 0.5 * width / ORB_W)
        out = 1.0 - (1.0 - out) * (1.0 - np.clip(glow, 0, 1)[..., None] * halo_col * 0.50)

        # glossy table reflection
        ra = al_s[::-1, :].copy()
        rp = prem_s[::-1, :].copy()
        rows = np.arange(ch, dtype=np.float32)[:, None]
        fade = np.exp(-rows / (0.22 * ch)) * 0.42
        ra *= fade
        rp *= fade[..., None]
        ra = np.asarray(u8(ra).filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
        rp = np.asarray(u8(rp).filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
        ry0 = int(round(base_y - 3))
        ry1 = min(H, ry0 + ch)
        if ry1 > ry0 and sx1 > sx0:
            ra_c = ra[:ry1 - ry0, sx0 - px:sx1 - px]
            rp_c = rp[:ry1 - ry0, sx0 - px:sx1 - px]
            sl = out[ry0:ry1, sx0:sx1]
            out[ry0:ry1, sx0:sx1] = sl * (1.0 - ra_c[..., None]) + rp_c

        # contact shadow tight core + broad penumbra
        cx_p = px + cxp_local
        sh_t = np.exp(-0.5 * (((xx - cx_p) / (0.43 * pw_vis + 10.0)) ** 2 + ((yy - (base_y - 2.0)) / 9.0) ** 2))
        sh_b = np.exp(-0.5 * (((xx - cx_p) / (0.56 * pw_vis + 24.0)) ** 2 + ((yy - (base_y + 9.0)) / 27.0) ** 2))
        out = out * np.clip(1.0 - 0.66 * sh_t - 0.30 * sh_b, 0.10, 1.0)[..., None]

        # product (cool grade) + soft screen bloom
        prem_g = prem_s * tint + al_s[..., None] * lift
        if sy1 > sy0 and sx1 > sx0:
            al_c = al_s[sy0 - py:sy1 - py, sx0 - px:sx1 - px][..., None]
            sl = out[sy0:sy1, sx0:sx1]
            out[sy0:sy1, sx0:sx1] = sl * (1.0 - al_c) + prem_g[sy0 - py:sy1 - py, sx0 - px:sx1 - px]
        gp = blur_f(prem_s.mean(axis=2), 16)
        gl = np.zeros((H, W), dtype=np.float32)
        if sy1 > sy0 and sx1 > sx0:
            gl[sy0:sy1, sx0:sx1] = gp[sy0 - py:sy1 - py, sx0 - px:sx1 - px]
        out = 1.0 - (1.0 - out) * (1.0 - np.clip(gl, 0, 1)[..., None]
                                   * np.array([0.55, 0.72, 0.95], dtype=np.float32) * 0.20)
        # diagonal light beam sweeping across the product only (like opening 0-4 s)
        if t >= BEAM_T0:
            te = min(1.0, max(0.0, (t - BEAM_T0) / (BEAM_T1 - BEAM_T0)))
            te = te * te * (3.0 - 2.0 * te)
            u0 = U_MIN + (U_MAX - U_MIN) * te
            band = np.exp(-0.5 * ((BEAM_U - u0) / SIG) ** 2)
            core = np.exp(-0.5 * ((BEAM_U - u0) / (SIG * 0.36)) ** 2)
            env = math.sin(math.pi * te) ** 0.6 if 0.0 < te < 1.0 else 0.0
            pm = blur_f(mc, 2.0)
            sweep = (0.34 * band + 0.20 * core) * env * pm
            out = out + sweep[..., None] * BEAM_COL
        return np.clip(out, 0.0, 1.0)

    def frame(t):
        # dissolve weight
        w = sstep(T_DIS_0, T_DIS_1, t)
        if w <= 0.0005:
            return O_plate
        # during dissolve keep the product aligned with the orbit end pose (no double-edge ghost);
        # after the dissolve has fully taken over, ease back/up to the preview pose
        if t <= T_DIS_1:
            width, base_y, cx = ORB_W, ORB_BASE, ORB_CX
        else:
            e = sstep(T_DIS_1, T_POSE_1, t)
            width = lerp(ORB_W, PW0, e)
            base_y = lerp(ORB_BASE, BASE0, e)
            cx = lerp(ORB_CX, CX0, e)
            if t > T_POSE_1:
                k = sstep(T_POSE_1, DUR, t)
                width = PW0 * (1.0 + PUSH * k)
        E = stage(t, width, base_y, cx)
        out = O_plate * (1.0 - w) + E * w
        return np.clip(out, 0.0, 1.0)

    chk = os.path.join(HERE, "end_check")
    if args.preview:
        os.makedirs(chk, exist_ok=True)
        for i, t in enumerate([0.0, 0.25, 0.45, 0.65, 0.85, 1.4, 1.9, 2.4, 2.9]):
            arr = frame(t)
            Image.fromarray((arr * 255.0 + 0.5).astype(np.uint8)).save(
                os.path.join(chk, f"end2_prev_{i}_{t:.2f}.jpg"), quality=91)
        print("preview done")
        return

    only = {int(x) for x in args.only.split(",") if x} if args.only else set()
    for k in range(N):
        if only and (k + 1) not in only:
            continue
        t = k / FPS
        arr = frame(t)
        Image.fromarray((arr * 255.0 + 0.5).astype(np.uint8)).save(
            os.path.join(args.out, f"end_{k + 1:04d}.png"), compress_level=1)
        if (k + 1) % 30 == 0:
            print("frame", k + 1, "/", N, flush=True)
    print("done", N)


if __name__ == "__main__":
    main()
