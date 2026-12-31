"""Step 0: extract 1080p + 4K frames, make timeline contact sheets and grid overlays for calibration.

Run on the render host (needs ffmpeg + python3 with PIL/numpy/cv2, or sam2 venv):
  python inspect_source.py --config config.json [--probe-n 24]

Frames are extracted from frame 0 up to end_fi (global 0-based fi -> f_{fi+1:04d}.jpg).
"""
import argparse
import json
import math
import os
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import load_config


def find_tool(name):
    from shutil import which
    p = which(name)
    if p:
        return p
    try:
        import imageio_ffmpeg
        if name == "ffmpeg":
            return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    raise RuntimeError(f"{name} not found in PATH")


def extract(cfg, ffmpeg, pattern, width, height):
    out_dir = os.path.join(cfg["work_dir"], pattern)
    os.makedirs(out_dir, exist_ok=True)
    # extract from frame 0 through end_fi so global indices match everywhere
    n = int(cfg["end_fi"]) + 1
    cmd = [ffmpeg, "-y", "-v", "error", "-i", cfg["video_path"], "-vf", f"scale={width}:{height}",
           "-frames:v", str(n), "-start_number", "1", "-q:v", "2", os.path.join(out_dir, "f_%04d.jpg")]
    print("RUN:", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)
    return out_dir


def grid_overlay(src, dst, step=100):
    im = Image.open(src).convert("RGB")
    d = ImageDraw.Draw(im)
    W, H = im.size
    for x in range(0, W, step):
        d.line([(x, 0), (x, H)], fill=(0, 255, 180) if x % 500 == 0 else (0, 140, 120), width=2 if x % 500 == 0 else 1)
        d.text((x + 3, 4), str(x), fill=(0, 255, 200))
    for y in range(0, H, step):
        d.line([(0, y), (W, y)], fill=(0, 255, 180) if y % 500 == 0 else (0, 140, 120), width=2 if y % 500 == 0 else 1)
        d.text((4, y + 3), str(y), fill=(0, 255, 200))
    im.save(dst, quality=92)


def sheet(paths, labels, out, cols=4):
    tw, th = 480, 270
    rows = math.ceil(len(paths) / cols)
    im = Image.new("RGB", (cols * tw, rows * th), (12, 14, 20))
    d = ImageDraw.Draw(im)
    for i, (p, lb) in enumerate(zip(paths, labels)):
        t = Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS)
        ox, oy = (i % cols) * tw, (i // cols) * th
        im.paste(t, (ox, oy))
        d.rectangle([ox, oy, ox + 170, oy + 22], fill=(0, 0, 0))
        d.text((ox + 6, oy + 5), lb, fill=(0, 255, 210))
    im.save(out, quality=90)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--probe-n", type=int, default=24)
    args = ap.parse_args()
    cfg = load_config(args.config)
    ff = find_tool("ffmpeg")
    probe_dir = os.path.join(cfg["work_dir"], "probe")
    os.makedirs(probe_dir, exist_ok=True)

    d1080 = extract(cfg, ff, "frames1080", 1920, 1080)
    d4k = extract(cfg, ff, "frames4k", 3840, 2160)

    last = int(cfg["end_fi"])
    n = min(args.probe_n, last + 1)
    idxs = sorted(set(int(round(i * last / max(1, n - 1))) for i in range(n)))
    paths = [os.path.join(d1080, f"f_{i+1:04d}.jpg") for i in idxs]
    fps = cfg["fps"]
    sheet(paths, [f"fi={i} t={i/fps:.2f}s" for i in idxs], os.path.join(probe_dir, "timeline_grid.jpg"), cols=4)

    # full-res grid overlay of 3 representative frames to measure panel corners & box
    for j, fi in enumerate([cfg["start_fi"], (int(cfg["start_fi"]) + last) // 2, last]):
        grid_overlay(os.path.join(d1080, f"f_{fi+1:04d}.jpg"), os.path.join(probe_dir, f"grid_f_{fi:04d}.jpg"), step=100)
    meta = {"start_fi": cfg["start_fi"], "end_fi": last, "n_frames": last + 1, "fps": fps,
            "dirs": {"f1080": d1080, "f4k": d4k}}
    with open(os.path.join(cfg["work_dir"], "inspect_meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    print("saved timeline_grid.jpg and grid_f_XXXX.jpg to", probe_dir)


if __name__ == "__main__":
    main()
