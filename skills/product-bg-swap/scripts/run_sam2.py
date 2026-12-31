"""Step 1: SAM2 video segmentation with box + point prompts on a reference frame.

Run with the SAM2 venv python on the GPU host:
  ~/venvs/sam2/bin/python run_sam2.py --config config.json

Notes:
- SAM2 requires pure numeric file names in the input folder -> symlink local 00000.jpg -> global f_{fi+1:04d}.jpg.
- Masks are written back under GLOBAL frame index: masks/m_{fi:04d}.png.
"""
import argparse
import inspect
import json
import os
import sys
import numpy as np
import torch
from PIL import Image, ImageDraw
from sam2.build_sam import build_sam2_video_predictor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import load_config


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    sc = cfg["sam2"]
    ROOT = cfg["work_dir"]
    start_fi, end_fi = int(cfg["start_fi"]), int(cfg["end_fi"])
    local_n = end_fi - start_fi + 1

    FRAMES = os.path.join(ROOT, "frames_num")
    os.makedirs(FRAMES, exist_ok=True)
    for dst in os.listdir(FRAMES):
        os.remove(os.path.join(FRAMES, dst))
    for li, gi in enumerate(range(start_fi, end_fi + 1)):
        src = os.path.join(ROOT, "frames1080", f"f_{gi+1:04d}.jpg")
        os.symlink(src, os.path.join(FRAMES, f"{li:05d}.jpg"))

    OUT = os.path.join(ROOT, "masks")
    os.makedirs(OUT, exist_ok=True)
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True

    ckpt = sc.get("ckpt", os.path.expanduser("~/models/sam2.1_hiera_large.pt"))
    cfg_name = sc.get("cfg", "configs/sam2.1/sam2.1_hiera_l.yaml")
    predictor = build_sam2_video_predictor(cfg_name, ckpt)

    kw = {}
    sig = inspect.signature(predictor.init_state)
    for k in ("offload_video_to_cpu", "offload_state_to_cpu"):
        if k in sig.parameters:
            kw[k] = True

    ann_global = int(sc["ann_fi"])
    assert start_fi <= ann_global <= end_fi, "ann_fi must lie inside [start_fi, end_fi]"
    ann_local = ann_global - start_fi
    box = np.array(sc["box"], dtype=np.float32) if sc.get("box") else None
    pos = np.array(sc.get("pos_points", []), dtype=np.float32).reshape(-1, 2)
    neg = np.array(sc.get("neg_points", []), dtype=np.float32).reshape(-1, 2)
    pts = np.concatenate([pos, neg], axis=0) if (len(pos) or len(neg)) else None
    lbls = np.concatenate([np.ones(len(pos), np.int32), np.zeros(len(neg), np.int32)]) if pts is not None else None

    masks = {}
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
        state = predictor.init_state(video_path=FRAMES, **kw)
        predictor.add_new_points_or_box(state, frame_idx=ann_local, obj_id=1, points=pts, labels=lbls, box=box)
        for rev in (True, False):
            for li, _, logits in predictor.propagate_in_video(state, start_frame_idx=ann_local, reverse=rev):
                masks[li] = (logits[0, 0] > 0.0).cpu().numpy()
                if li % 25 == 0:
                    print(f"prop rev={rev} local {li} global {start_fi + li} area {masks[li].sum()}", flush=True)

    meta = {}
    for li, gi in enumerate(range(start_fi, end_fi + 1)):
        m = masks[li]
        ys, xs = np.where(m)
        bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None
        meta[str(gi)] = {"bbox": bbox, "area": int(m.sum())}
        Image.fromarray((m * 255).astype(np.uint8)).save(os.path.join(OUT, f"m_{gi:04d}.png"))
    with open(os.path.join(ROOT, "mask_meta.json"), "w") as f:
        json.dump(meta, f)

    # QA sheet: 12 evenly spaced frames across the segment
    probe = os.path.join(ROOT, "probe")
    os.makedirs(probe, exist_ok=True)
    idxs = [int(round(i * (local_n - 1) / 11)) for i in range(12)]
    sheet = Image.new("RGB", (1920, 1440), (15, 15, 15))
    dr = ImageDraw.Draw(sheet)
    for k, li in enumerate(idxs):
        gi = start_fi + li
        im = np.asarray(Image.open(os.path.join(FRAMES, f"{li:05d}.jpg"))).astype(np.float32)
        m = masks[li]
        im[~m] = im[~m] * 0.28 + np.array([60, 0, 60]) * 0.72
        pil = Image.fromarray(im.astype(np.uint8)).resize((640, 360), Image.LANCZOS)
        ox, oy = (k % 3) * 640, (k // 3) * 360
        sheet.paste(pil, (ox, oy))
        dr.text((ox + 8, oy + 8), f"fi={gi} t={gi/cfg['fps']:.2f}s area={int(m.sum())}", fill=(0, 255, 200))
    sheet.save(os.path.join(probe, "mask_qa_12.jpg"), quality=92)
    print("DONE masks", len(masks), flush=True)


if __name__ == "__main__":
    main()
