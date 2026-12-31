"""Step 3: build per-frame camera + source-frame mapping (virtual_cams.json).

Run: python make_virtual_plan.py --config config.json

Each entry in config.shots:
  {
    "label": "OVERVIEW",
    "length": 144,                  # output frames in this shot (hard cuts between shots)
    "src_start": 0,                 # source global fi at shot frame 0; advances by 1 each frame
    "mode": "linear",               # "linear" | "arc" | "track"
    # linear:
    "C_from": [..], "C_to": [..], "target_from": [..], "target_to": [..],
    "f_scale_from": 1.05, "f_scale_to": 1.14,
    # arc (for linear use mode="linear" instead):
    "radius": 0.336, "height": 0.066, "yaw_deg_from": -6.5, "yaw_deg_to": 5.0,
    "center_offset_x": 0.004, "center_offset_z": 0.0,
    # track: uses smoothed tracked camera directly (ignores C_*/target_*, applies optional f_scale)
  }
If config.shots is omitted, a single 'track' shot of length (end_fi - start_fi + 1) is built from
tracked poses (classic stabilized single-take background replacement).
"""
import argparse
import json
import math
import os
import sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import load_config, corners_obj, project_cv, look_at_cam


def lerp(a, b, s):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return (a + (b - a) * s).tolist()


def build_plan(cfg, track=None):
    W_m, H_m = float(cfg["W_m"]), float(cfg["H_m"])
    Y_DESK = float(cfg["Y_desk"])
    F_BASE = float(cfg["f_px"])
    FPS = float(cfg["fps"])
    co = corners_obj(W_m, H_m)

    shots = cfg.get("shots")
    if not shots:
        n = int(cfg["end_fi"]) - int(cfg["start_fi"]) + 1
        shots = [{"label": "MAIN", "length": n, "src_start": int(cfg["start_fi"]), "mode": "track"}]

    virt, shot_starts = [], []
    fi_v = 0
    for si, sh in enumerate(shots):
        L = int(sh["length"])
        src0 = int(sh["src_start"])
        mode = sh.get("mode", "linear")
        label = sh.get("label", f"SHOT {si+1}")
        shot_starts.append(fi_v)
        for k in range(L):
            s = k / max(1, L - 1)
            fi_src = src0 + k
            if mode == "track":
                if track is None:
                    with open(os.path.join(cfg["work_dir"], "camera_track.json")) as f:
                        track = json.load(f)
                p = track["poses"][str(fi_src)]
                R_cam_obj = np.array(p["R_cam_obj"], float)
                C = np.array(p["C_obj"], float)
                R_cv, t_cv = np.array(p["R"], float), np.array(p["t"], float)
                f_px = float(p.get("f_px", F_BASE)) * float(sh.get("f_scale_from", 1.0))
            elif mode == "arc":
                yaw = math.radians(sh["yaw_deg_from"] + (sh["yaw_deg_to"] - sh["yaw_deg_from"]) * s)
                Rz = float(sh["radius"])
                C = np.array([Rz * math.sin(yaw) + sh.get("center_offset_x", 0.0),
                              float(sh["height"]),
                              Rz * math.cos(yaw) + sh.get("center_offset_z", 0.0)])
                target = lerp(sh["target_from"], sh["target_to"], s)
                R_cam_obj, R_cv, t_cv = look_at_cam(C, target)
                f_px = F_BASE * (sh.get("f_scale_from", 1.0) + (sh.get("f_scale_to", sh.get("f_scale_from", 1.0)) - sh.get("f_scale_from", 1.0)) * s)
            else:  # linear
                C = np.array(lerp(sh["C_from"], sh["C_to"], s))
                target = lerp(sh["target_from"], sh["target_to"], s)
                R_cam_obj, R_cv, t_cv = look_at_cam(C, target)
                fs0, fs1 = float(sh.get("f_scale_from", 1.0)), float(sh.get("f_scale_to", sh.get("f_scale_from", 1.0)))
                f_px = F_BASE * (fs0 + (fs1 - fs0) * s)
            cp = project_cv(f_px, R_cv, t_cv, co)
            virt.append({
                "fi_v": fi_v, "shot": si, "k": k, "t": fi_v / FPS, "t_shot": k / FPS,
                "fi_src": int(fi_src), "label": label,
                "C_obj": [float(x) for x in C], "target": [float(x) for x in target] if mode != "track" else None,
                "R_cam_obj": np.asarray(R_cam_obj).tolist(), "R_cv": np.asarray(R_cv).tolist(), "t_cv": np.asarray(t_cv).tolist(),
                "f_px": float(f_px), "corners_px": cp.tolist(),
            })
            fi_v += 1

    out = {"fps": FPS, "W_m": W_m, "H_m": H_m, "Y_desk": Y_DESK, "shots": len(shots),
           "shot_starts": shot_starts, "shot_len": shots[0]["length"] if len({s["length"] for s in shots}) == 1 else None,
           "frames": virt}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    cfg = load_config(args.config)
    out = build_plan(cfg)
    for v in out["frames"]:
        if v["fi_src"] < 0:
            raise ValueError(f"negative fi_src at fi_v={v['fi_v']}")
        if np.asarray(v["C_obj"])[2] <= 0.05:
            raise ValueError(f"virtual camera too close / behind panel at fi_v={v['fi_v']}: C={v['C_obj']}")
    path = os.path.join(cfg["work_dir"], "virtual_cams.json")
    with open(path, "w") as f:
        json.dump(out, f)
    for fi in [0] + out["shot_starts"][1:] + [len(out["frames"]) - 1]:
        v = out["frames"][fi]
        cp = np.array(v["corners_px"])
        print(f"shot{v['shot']} fi_v={fi:3d} src={v['fi_src']:3d} TL=({cp[0,0]:.0f},{cp[0,1]:.0f}) BR=({cp[2,0]:.0f},{cp[2,1]:.0f}) label={v['label']}")
    print("saved", path, len(out["frames"]))


if __name__ == "__main__":
    main()
