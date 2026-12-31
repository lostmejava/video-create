"""Step 2: planar homography tracking + grid solvePnP pose estimation + SO(3) matrix smoothing.

Run on GPU host (or any host with cv2/numpy/PIL):
  python track_pose.py --config config.json

Inputs from config:
  track.ref_fi: 0-based reference frame where ref_corners_px are measured
  track.ref_corners_px: [TL, TR, BR, BL] on the front/panel plane (Z=0), ordered around the face
  W_m, H_m: physical width/height of that reference quadrilateral in meters
  f_px: focal length in pixels (default 1066.67 for DJI Pocket 3 equiv. 20mm)

IMPORTANT: ref_corners_px defines the physical plane Y in [0, H_m]. For the 0728 rear panel it is the
outer face quad (W_m=0.446, H_m=0.0889) whose bottom sits slightly ABOVE the desk; skirt/foot bands are
then projected relative to that same coordinate frame.
"""
import argparse
import json
import os
import sys
import numpy as np
import cv2
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import load_config, corners_obj, smooth_R_SO3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    ROOT = cfg["work_dir"]
    FRAMES = os.path.join(ROOT, "frames1080")
    tc = cfg["track"]
    REF = int(tc["ref_fi"])
    ref_corners = np.array(tc["ref_corners_px"], dtype=np.float64)
    W_m, H_m, f_px = float(cfg["W_m"]), float(cfg["H_m"]), float(cfg["f_px"])
    sigma = float(tc.get("smooth_sigma", 2.5))
    max_step_m = float(tc.get("max_step_m", 0.02))

    # Track every frame needed by the timeline or virtual shots (continuous LK propagation from REF).
    max_fi = int(cfg["end_fi"])
    for s in cfg.get("shots", []):
        max_fi = max(max_fi, int(s["src_start"]) + int(s["length"]) - 1)
    START, END = int(cfg.get("track_start_fi", 0)), max_fi

    def load_gray(fi):
        return cv2.imread(os.path.join(FRAMES, f"f_{fi+1:04d}.jpg"), cv2.IMREAD_GRAYSCALE)

    g_ref = load_gray(REF)
    plane_uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=np.float32)
    H_ref_uv2pix = cv2.getPerspectiveTransform(plane_uv, ref_corners.astype(np.float32))

    mask = np.zeros_like(g_ref)
    poly_in = cv2.perspectiveTransform(np.array([[[0.02, 0.05], [0.98, 0.05], [0.98, 0.95], [0.02, 0.95]]], np.float32), H_ref_uv2pix)[0]
    cv2.fillConvexPoly(mask, poly_in.astype(np.int32), 255)
    p0 = cv2.goodFeaturesToTrack(g_ref, maxCorners=500, qualityLevel=0.008, minDistance=6, mask=mask, blockSize=5)
    orig_pts = p0.reshape(-1, 2).astype(np.float64)
    uv0 = cv2.perspectiveTransform(p0.reshape(-1, 1, 2), np.linalg.inv(H_ref_uv2pix)).reshape(-1, 2)

    H_map = {REF: H_ref_uv2pix}

    def track_dir(step):
        ids = np.arange(len(orig_pts))
        cur_pts = orig_pts.reshape(-1, 1, 2).astype(np.float32).copy()
        prev_g = g_ref
        fis = range(REF - 1, START - 1, -1) if step < 0 else range(REF + 1, END + 1, 1)
        for fi in fis:
            g = load_gray(fi)
            nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_g, g, cur_pts, None, winSize=(25, 25), maxLevel=4,
                                                  criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
            back, _, _ = cv2.calcOpticalFlowPyrLK(g, prev_g, nxt, None, winSize=(25, 25), maxLevel=4)
            fb = np.linalg.norm(back.reshape(-1, 2) - cur_pts.reshape(-1, 2), axis=1)
            keep = (st.reshape(-1) == 1) & (fb < 0.8)
            old_ids = ids[keep]
            pts_new = nxt.reshape(-1, 2)[keep]
            H_uv2pix, inl = cv2.findHomography(uv0[old_ids], pts_new, cv2.RANSAC, 2.0)
            if H_uv2pix is not None and inl is not None and inl.sum() >= 20:
                im = inl.reshape(-1) == 1
                old_ids = old_ids[im]
                pts_new = pts_new[im]
                H_map[fi] = H_uv2pix
            else:
                H_map[fi] = H_map[fi - step]
            ids = old_ids
            cur_pts = pts_new.reshape(-1, 1, 2).astype(np.float32)
            prev_g = g
            if fi % 50 == 0 or fi in (START, END):
                print(f"fi={fi} tracked inliers={len(ids)}", flush=True)

    track_dir(-1)
    track_dir(1)

    K = np.array([[f_px, 0, 960.0], [0, f_px, 540.0], [0, 0, 1.0]])
    co = corners_obj(W_m, H_m)
    grid_uv = np.stack(np.meshgrid(np.linspace(0.03, 0.97, 12), np.linspace(0.06, 0.94, 6)), axis=-1).reshape(-1, 2)
    obj3d = np.stack([(grid_uv[:, 0] - 0.5) * W_m, (1.0 - grid_uv[:, 1]) * H_m, np.zeros(len(grid_uv))], axis=1).astype(np.float64)

    fis = list(range(START, END + 1))
    Rs_raw, ts, raw_corners, rms_list = [], [], [], []
    for fi in fis:
        img_pts = cv2.perspectiveTransform(grid_uv.reshape(-1, 1, 2).astype(np.float32), H_map[fi]).reshape(-1, 2)
        _, rvec, t = cv2.solvePnP(obj3d, img_pts, K, None, flags=cv2.SOLVEPNP_ITERATIVE)
        proj, _ = cv2.projectPoints(obj3d, rvec, t, K, None)
        rms_list.append(float(np.sqrt(np.mean(np.sum((proj.reshape(-1, 2) - img_pts) ** 2, axis=1)))))
        R, _ = cv2.Rodrigues(rvec)
        Rs_raw.append(R)
        ts.append(t[:, 0])
        pr = (K @ (R @ co.T + t[:, None])).T
        raw_corners.append((pr[:, :2] / pr[:, 2:3]))
    print(f"f_px={f_px} solvePnP reprojection RMS mean={np.mean(rms_list):.3f}px max={np.max(rms_list):.3f}px")

    Rs, ts_s = smooth_R_SO3(Rs_raw, ts, sigma=sigma)
    M_bc = np.diag([1.0, -1.0, -1.0])
    poses, cs_list = {}, []
    for i, fi in enumerate(fis):
        R, t = Rs[i], ts_s[i]
        C_obj = -R.T @ t
        cs_list.append(C_obj)
        poses[str(fi)] = {
            "fi": fi, "file": f"f_{fi+1:04d}.jpg",
            "R": R.tolist(), "t": t.tolist(),
            "C_obj": C_obj.tolist(), "R_cam_obj": (R.T @ M_bc).tolist(),
            "corners_px": (lambda pr: (pr[:, :2] / pr[:, 2:3]).tolist())((K @ (R @ co.T + t[:, None])).T),
            "raw_corners_px": raw_corners[i].tolist(),
        }

    cs = np.array(cs_list)
    steps = [float(np.linalg.norm(cs[i] - cs[i - 1])) for i in range(1, len(cs))] or [0.0]
    print("C_obj ranges: X", np.round([cs[:, 0].min(), cs[:, 0].max()], 3),
          "Y", np.round([cs[:, 1].min(), cs[:, 1].max()], 3),
          "Z", np.round([cs[:, 2].min(), cs[:, 2].max()], 3))
    print("max C step jump (m):", round(max(steps), 4))
    assert max(steps) < max_step_m, f"camera trajectory jump too large ({max(steps):.4f}m); check tracking drift"
    assert np.all(cs[:, 2] > 0.2), "camera went behind reference plane"

    out_json = os.path.join(ROOT, "camera_track.json")
    with open(out_json, "w") as f:
        json.dump({"f_px": f_px, "W_m": W_m, "H_m": H_m, "ref_corners": ref_corners.tolist(),
                   "start_fi": START, "end_fi": END, "poses": poses}, f)

    # QA sheet on 9 evenly spaced frames inside [max(START, cfg.start_fi), cfg.end_fi]
    lo, hi = max(START, int(cfg["start_fi"])), int(cfg["end_fi"])
    qf = sorted(set(int(round(lo + (hi - lo) * k / 8)) for k in range(9)))
    sheet = Image.new("RGB", (1920, 1080), (15, 15, 15))
    for k, fi in enumerate(qf):
        im = Image.open(os.path.join(FRAMES, f"f_{fi+1:04d}.jpg")).convert("RGB").resize((640, 360))
        d = ImageDraw.Draw(im)
        pts = [(x / 3.0, y / 3.0) for x, y in poses[str(fi)]["corners_px"]]
        d.polygon(pts, outline=(0, 255, 0), width=2)
        for (x, y) in pts:
            d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(255, 0, 255))
        d.text((6, 6), f"fi={fi} t={fi/cfg['fps']:.2f}s", fill=(0, 255, 255))
        sheet.paste(im, ((k % 3) * 640, (k // 3) * 360))
    probe = os.path.join(ROOT, "probe")
    os.makedirs(probe, exist_ok=True)
    sheet.save(os.path.join(probe, "pose_track_qa.jpg"), quality=92)
    print("saved camera_track.json and pose_track_qa.jpg")


if __name__ == "__main__":
    main()
