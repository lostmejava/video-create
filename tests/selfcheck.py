"""Offline self-check for the product-bg-swap skill scripts (numpy + cv2 only; no GPU/Blender needed).

Run: python tests/selfcheck.py
If REF_0728_VIRTUAL_JSON env var points to a reference virtual_cams.json from the original run,
also asserts the generic planner reproduces it frame-for-frame.
"""
import json
import math
import os
import sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "product-bg-swap", "scripts")
sys.path.insert(0, SCRIPTS)

from config import load_config, look_at_cam, project_cv, corners_obj, smooth_R_SO3  # noqa: E402
import make_virtual_plan  # noqa: E402
import split_shots  # noqa: E402


def main():
    cfg0728 = os.path.join(ROOT, "examples", "noxcom_0728_rear.config.json")
    cfg = load_config(cfg0728)
    plan = make_virtual_plan.build_plan(cfg)
    assert len(plan["frames"]) == 432
    assert plan["shot_starts"] == [0, 144, 288]

    # 1. look_at_cam: target must project to image center (960, 540)
    for C, tgt in [([0.016, 0.126, 0.342], [0, 0.053, 0]), ([-0.03, 0.08, 0.3], [0.02, 0.04, 0])]:
        _, R_cv, t_cv = look_at_cam(C, tgt)
        uv = project_cv(1000, R_cv, t_cv, np.array([tgt]))[0]
        assert np.linalg.norm(uv - np.array([960, 540])) < 1e-6, f"look_at off center: {uv}"

    # 2. equivalence with original verified 0728 plan
    ref_p = os.environ.get("REF_0728_VIRTUAL_JSON", "")
    if ref_p and os.path.exists(ref_p):
        ref = json.load(open(ref_p))
        max_c, max_r, max_f = 0.0, 0.0, 0.0
        for a, b in zip(plan["frames"], ref["frames"]):
            assert a["fi_src"] == b["fi_src"]
            max_c = max(max_c, float(np.max(np.abs(np.array(a["C_obj"]) - np.array(b["C_obj"])))))
            max_r = max(max_r, float(np.max(np.abs(np.array(a["R_cam_obj"]) - np.array(b["R_cam_obj"])))))
            max_f = max(max_f, abs(a["f_px"] - b["f_px"]))
        print(f"vs original 0728 plan: max|dC|={max_c:.2e} max|dR|={max_r:.2e} max|df|={max_f:.2e}")
        assert max_c < 1e-9 and max_r < 1e-9 and max_f < 1e-9

    # 3. crop coordinate chain: p_out = H @ S @ p_crop  <=>  p_crop = S^-1 H^-1 p_out, stays inside crop
    import cv2
    v = plan["frames"][350]  # close-up zoom frame
    src_uv = np.array([[200.0, 440.0], [1620.0, 442.0], [1615.0, 726.0], [209.0, 722.0]], np.float32)
    dst_uv = np.array(v["corners_px"], np.float32)
    H = cv2.getPerspectiveTransform(src_uv, dst_uv)
    x0, y0, x1, y1 = 300, 500, 3100, 2500
    S = np.array([[0.5, 0, x0 * 0.5], [0, 0.5, y0 * 0.5], [0, 0, 1.0]])
    Hc = H @ S
    test_out = np.array([[[960.0, 540.0]], [[100.0, 200.0]], [[1800.0, 900.0]]])
    p1080 = cv2.perspectiveTransform(test_out.astype(np.float32), np.linalg.inv(H)).reshape(-1, 2)
    p4 = 2.0 * p1080
    pcrop = (p4 - np.array([x0, y0])).astype(np.float32)
    back_out = cv2.perspectiveTransform(pcrop.reshape(-1, 1, 2), Hc.astype(np.float32)).reshape(-1, 2)
    assert np.max(np.abs(back_out - test_out.reshape(-1, 2))) < 0.05

    # 4. SO(3) smoothing near pi (Rodrigues would flip sign here)
    ang = np.linspace(math.pi - 0.3, math.pi + 0.3, 40)
    Rs_raw = np.array([[[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]] for a in ang])
    # create sign-flipped rodrigues branch in raw angles to emulate instability: matrix space has no branch cut
    Rs, _ = smooth_R_SO3(Rs_raw, np.zeros((40, 3)), sigma=2.5)
    for i, R in enumerate(Rs):
        assert abs(np.linalg.det(R) - 1.0) < 1e-9
        assert np.max(np.abs(R.T @ R - np.eye(3))) < 1e-9
    jumps = [np.linalg.norm(Rs[i] - Rs[i - 1]) for i in range(1, len(Rs))]
    assert max(jumps) < 0.05

    # 5. split plan exact non-overlapping coverage
    segs = split_shots.plan_segments(plan, ["A", "B", "C"])
    assert segs == [(0, 143, "A"), (144, 287, "B"), (288, 431, "C")], segs

    print("ALL SELF-CHECKS PASSED")


if __name__ == "__main__":
    main()
