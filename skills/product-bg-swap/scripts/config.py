"""Shared config loader for the product-bg-swap pipeline.

All frame indices (`fi`, `ref_fi`, `src_start`) are 0-based indices in the ORIGINAL video.
Extracted frames on disk are named f_{fi+1:04d}.jpg and masks m_{fi:04d}.png using that global index.
"""
import json
import math
import os
import numpy as np

DEFAULT_F_PX = 1066.67  # DJI Pocket 3 equiv. 20mm @ 1920px width: 1920 / (2*tan(horizontal fov/2))


def load_config(path):
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["_config_path"] = os.path.abspath(path)
    cfg_dir = os.path.dirname(os.path.abspath(path))
    for key in ("work_dir", "video_path"):
        if key not in cfg:
            raise KeyError(f"config missing required key '{key}'")
        if key == "work_dir" and not os.path.isabs(cfg[key]):
            # work_dir is usually a Linux path on the render host; keep as given unless local & relative
            pass
    W_m = cfg["W_m"]
    H_m = cfg["H_m"]
    cfg.setdefault("f_px", DEFAULT_F_PX)
    cfg.setdefault("Y_desk", -0.008)
    cfg.setdefault("skirt_top_y", 0.018)
    cfg.setdefault("foot_darken", True)
    cfg.setdefault("fps", 60000.0 / 1001.0)
    cfg.setdefault("start_fi", 0)
    if "end_fi" not in cfg:
        if cfg.get("shots"):
            # shots source frames must all be extracted and tracked
            max_src = max(int(s["src_start"]) + int(s["length"]) - 1 for s in cfg["shots"])
            cfg["end_fi"] = max(int(cfg["start_fi"]) + sum(int(s["length"]) for s in cfg["shots"]) - 1, max_src)
        else:
            cfg["end_fi"] = int(cfg["start_fi"]) + 143
    cfg.setdefault("backdrop", {})
    cfg["backdrop"].setdefault("z_bg", -0.42)
    cfg["backdrop"].setdefault("width", 3.2)
    cfg["backdrop"].setdefault("top_frac", 0.6875)  # fraction of backdrop image above Y_desk
    cfg["backdrop"].setdefault("samples", 20)
    img = cfg["backdrop"].get("image", "bg_A_optics_lab.jpg")
    if not os.path.isabs(img):
        cands = [
            os.path.join(cfg_dir, img),
            os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", img)),
        ]
        for cand in cands:
            if os.path.exists(cand):
                img = os.path.abspath(cand)
                break
        else:
            raise FileNotFoundError(f"backdrop image not found in config dir or bundled assets: {img}")
    cfg["backdrop"]["image"] = os.path.abspath(img)
    cfg.setdefault("fx", {})
    cfg["fx"].setdefault("enabled", True)
    cfg["fx"].setdefault("title", cfg.get("product_name", "PRODUCT"))
    cfg["fx"].setdefault("subtitle_prefix", cfg.get("product_model", ""))
    cfg["fx"].setdefault("chip", "SYSTEM  STANDBY")
    cfg["fx"].setdefault("callouts", [])
    return cfg


def corners_obj(W_m, H_m):
    # TL, TR, BR, BL on front plane Z=0, Y up, X right
    return np.array([[-W_m / 2, H_m, 0], [W_m / 2, H_m, 0], [W_m / 2, 0, 0], [-W_m / 2, 0, 0]], dtype=np.float64)


def project_cv(f_px, R_cv, t_cv, pts_xyz, cx=960.0, cy=540.0):
    q = (np.asarray(R_cv) @ np.asarray(pts_xyz, dtype=np.float64).T).T + np.asarray(t_cv)
    u = f_px * q[:, 0] / q[:, 2] + cx
    v = f_px * q[:, 1] / q[:, 2] + cy
    return np.stack([u, v], axis=1)


def look_at_cam(C, target):
    """Blender-style camera frame (x right, y up, -z forward) at C looking at target.

    CRITICAL: OpenCV R_cv is (R_cam_obj @ M_bc).T, NOT (R_cam_obj).T @ M_bc.
    """
    C = np.asarray(C, dtype=np.float64)
    target = np.asarray(target, dtype=np.float64)
    f = target - C
    f /= np.linalg.norm(f)
    z_b = -f
    up = np.array([0.0, 1.0, 0.0])
    x_b = np.cross(up, z_b)
    x_b /= np.linalg.norm(x_b)
    y_b = np.cross(z_b, x_b)
    R_cam_obj = np.column_stack([x_b, y_b, z_b])
    M_bc = np.diag([1.0, -1.0, -1.0])
    R_cv = (R_cam_obj @ M_bc).T
    t_cv = -R_cv @ C
    return R_cam_obj, R_cv, t_cv


def gauss1d(arr, sigma=2.5):
    arr = np.asarray(arr, dtype=np.float64)
    k = int(4 * sigma) * 2 + 1
    x = np.arange(k) - k // 2
    w = np.exp(-0.5 * (x / sigma) ** 2)
    w /= w.sum()
    pad = np.pad(arr, [(k // 2, k // 2)] + [(0, 0)] * (arr.ndim - 1), mode="edge")
    out = np.zeros_like(arr)
    for i, wi in enumerate(w):
        out += wi * pad[i:i + len(arr)]
    return out


def smooth_R_SO3(Rs_raw, ts_raw, sigma=2.5):
    """Smooth rotation matrix elements (never Rodrigues vectors: sign flips near pi), then SVD back to SO(3)."""
    Rs_raw = np.asarray(Rs_raw, dtype=np.float64)
    Rs_s = np.empty_like(Rs_raw)
    for i in range(3):
        for j in range(3):
            Rs_s[:, i, j] = gauss1d(Rs_raw[:, i, j], sigma)
    ts_s = gauss1d(ts_raw, sigma)
    Rs = []
    for i in range(len(Rs_s)):
        U, _, Vt = np.linalg.svd(Rs_s[i])
        R = U @ Vt
        if np.linalg.det(R) < 0:
            R = U @ np.diag([1.0, 1.0, -1.0]) @ Vt
        Rs.append(R)
    return np.array(Rs), ts_s
