"""2D single light-beam overlay for the scan shot (144 f, 1920x1080).

A short soft diagonal light streak sweeps top -> bottom across the right OUT1-8 port columns
while the camera slowly pans down them. The beam is anchored to the projected port block per
frame (scan_probe.json) and clipped to the product silhouette (mask pass).
Frames are numbered 0001..0144 (24 fps, 6.0 s).

Usage: python make_scan_beams.py --in <raw frames dir> --out <out dir>
       [--probe scan_probe.json] [--mask <mask dir>] [--only 1,24]
"""
import argparse
import glob
import json
import os

import numpy as np
from PIL import Image

W, H = 1920, 1080
FPS = 24
N = 144
BEAM_COL = np.array([1.00, 0.975, 0.93], dtype=np.float32)   # warm white
SLOPE = -0.28            # dx/dy : gentle diagonal streak that stays on the OUT1-8 port block
XC0 = 600.0              # fallback beam x at frame mid-height when no probe
SIG1 = 27.0              # bright core half-width (px)
SIG2 = 90.0              # soft halo
HALO = 0.38
AMP = 0.58
BEAM_LEN = 120.0         # along-y sigma of the streak (short light, px)
F_START, F_END = 2.0, 138.0   # top -> bottom travel window (frames)


def smoothstep(a, b, v):
    t = np.clip((v - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def load_mask(path):
    if not path or not os.path.exists(path):
        return None
    m = Image.open(path)
    return np.asarray(m.split()[-1], dtype=np.float32) / 255.0


def add_beam(img, i, probe=None, mask=None):
    if i < F_START - 1 or i > F_END + 1:
        return img
    q = (i - F_START) / (F_END - F_START)
    q = q * q * (3 - 2 * q)                       # ease in/out
    yy = np.arange(H, dtype=np.float32)[:, None]
    xx = np.arange(W, dtype=np.float32)[None, :]
    XC, YC = XC0, H / 2.0
    yc = -BEAM_LEN * 1.6 + (H + BEAM_LEN * 3.2) * q   # fallback: screen top -> bottom
    if probe is not None:
        fr = probe.get("frames", {}).get(str(i))
        if fr and fr.get("ports"):
            pxs = [p[0] for p in fr["ports"].values()]
            pys = [p[1] for p in fr["ports"].values()]
            XC = (min(pxs) + max(pxs)) / 2.0
            top, bot = min(pys), max(pys)
            span = max(bot - top, 1.0)
            YC = (top + bot) / 2.0
            # sweep inside the port block itself: from the top row to the bottom row
            yc = top - 0.05 * span + 1.10 * span * q
    # slanted beam anchored on the port block: xc(y) = XC + SLOPE*(y - YC)
    u = xx - (XC + SLOPE * (yy - YC))
    dy = yy - yc
    fade = np.exp(-0.5 * (dy / BEAM_LEN) ** 2)    # shorter streak along the beam
    prof = np.exp(-0.5 * (u / SIG1) ** 2) + HALO * np.exp(-0.5 * (u / SIG2) ** 2)
    lum = np.clip(AMP * prof * fade, 0.0, 1.0)
    if mask is not None:
        lum = lum * mask                           # keep the light on the product only
    out = img.astype(np.float32) / 255.0
    out = 1.0 - (1.0 - out) * (1.0 - lum[..., None] * BEAM_COL)   # screen blend
    return (np.clip(out, 0, 1) * 255.0 + 0.5).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", dest="outp", required=True)
    ap.add_argument("--probe", default="")
    ap.add_argument("--mask", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--prefix", default="scan")
    args = ap.parse_args()
    os.makedirs(args.outp, exist_ok=True)
    probe = None
    if args.probe and os.path.exists(args.probe):
        with open(args.probe) as fh:
            probe = json.load(fh)
    only = {int(x) for x in args.only.split(",") if x} if args.only else set()
    files = sorted(glob.glob(os.path.join(args.inp, "*.png")))
    for f in files:
        base = os.path.basename(f).rsplit(".", 1)[0]
        num = "".join(ch for ch in base.split("_")[-1] if ch.isdigit())
        if not num:
            continue
        n = int(num)
        if n < 1 or n > N or (only and n not in only):
            continue
        im = np.asarray(Image.open(f).convert("RGB"))
        mask = load_mask(os.path.join(args.mask, f"mask_{n:04d}.png")) if args.mask else None
        res = add_beam(im, n, probe, mask)
        Image.fromarray(res).save(os.path.join(args.outp, f"{args.prefix}_{n:04d}.png"), compress_level=1)
        print("beam", n, flush=True)


if __name__ == "__main__":
    main()
