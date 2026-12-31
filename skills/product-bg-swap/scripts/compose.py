"""Step 5: desk-contact-accurate composite (clean or FX) from 4K source frames + Blender background.

Run with a python that has cv2/numpy/PIL (e.g. ~/venvs/sam2/bin/python):
  python compose.py --config config.json [--preview] [--out-dir DIR]

Why this works (do not regress to shortcuts):
- Bottom skirt is built in 3D (Z=0 quad from skirt_top_y down to Y_desk) unioned with SAM2 mask;
  NEVER brighten-threshold upward/downward into the desk shadow (creates black wedges & stair-steps).
- Shiny silver feet inside Y in [Y_desk, 0.001] above lum 60 are darkened to cool dark grey.
- Product RGBA is warped DIRECTLY from 4K originals via H_1080 @ S (crop coords mapped back to 1080p
  by S = [[0.5,0,x0*0.5],[0,0.5,y0*0.5],[0,0,1]]). Source crop bbox comes from inverse-mapping the
  virtual viewport corners into orig-1080p, so close-ups never sample outside the crop.
- Reflection is true planar mirror of 3D corners about Y=Y_desk; contact shadow is 2-scale Gaussian
  under the bottom contour; cool blue grade separates lid from panel.
"""
import argparse
import math
import multiprocessing as mp
import os
import sys
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import load_config, corners_obj, project_cv

CFG = None
VDATA = None
TRACK = None
CORNER_OBJ = None
FONTS = {}


def clamp01(x):
    return 0.0 if x < 0 else (1.0 if x > 1 else x)


def smoothstep(a, b, x):
    t = clamp01((x - a) / (b - a + 1e-9))
    return t * t * (3 - 2 * t)


_rng = np.random.RandomState(42)
PARTICLES = [(float(_rng.uniform(0, 1920)), float(_rng.uniform(0, 1080)),
              float(_rng.uniform(10, 38)), float(_rng.uniform(1.6, 4.8)),
              float(_rng.uniform(0, 2 * math.pi))) for _ in range(38)]
CYAN = (70, 225, 255)


def _load_font(size, bold=False):
    cands = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for p in cands:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def init_worker(cfg_path):
    global CFG, VDATA, TRACK, CORNER_OBJ, FONTS
    import json
    CFG = load_config(cfg_path)
    with open(os.path.join(CFG["work_dir"], "virtual_cams.json"), encoding="utf-8") as f:
        VDATA = json.load(f)
    with open(os.path.join(CFG["work_dir"], "camera_track.json"), encoding="utf-8") as f:
        TRACK = json.load(f)
    CORNER_OBJ = corners_obj(CFG["W_m"], CFG["H_m"])
    FONTS = {"title": _load_font(24, True), "sub": _load_font(14), "box_t": _load_font(19, True),
             "box_s": _load_font(13), "chip": _load_font(15, True)}


def project_v(v, pts_xyz):
    return project_cv(v["f_px"], v["R_cv"], v["t_cv"], pts_xyz)


def orig_project(fi_src, pts_xyz):
    p = TRACK["poses"][str(int(fi_src))]
    return project_cv(F_ORIG(), p["R"], p["t"], pts_xyz)


def F_ORIG():
    return TRACK["f_px"]


def clean_orig_alpha_1080(fi_src):
    ROOT, W_m, Y_DESK = CFG["work_dir"], CFG["W_m"], CFG["Y_desk"]
    m = (np.asarray(Image.open(os.path.join(ROOT, "masks", f"m_{fi_src:04d}.png"))) > 127).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n > 1:
        big = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        m = (labels == big).astype(np.uint8)
    inset = float(CFG.get("skirt_inset_m", 0.0015))
    skirt3 = np.array([
        [-W_m / 2 + inset, CFG["skirt_top_y"], 0], [W_m / 2 - inset, CFG["skirt_top_y"], 0],
        [W_m / 2 - inset, Y_DESK, 0], [-W_m / 2 + inset, Y_DESK, 0],
    ], dtype=np.float32)
    cv2.fillConvexPoly(m, orig_project(fi_src, skirt3).astype(np.int32), 1)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    me = cv2.erode(m, np.ones((3, 3), np.uint8), iterations=1)
    a = cv2.GaussianBlur(me.astype(np.float32), (0, 0), 0.85)
    alpha = np.clip((a - 0.04) / 0.92, 0.0, 1.0)
    fband = None
    if CFG.get("foot_darken", True):
        fb = np.zeros((1080, 1920), np.uint8)
        fb3 = np.array([[-W_m / 2, CFG.get("foot_band_top_y", 0.001), 0], [W_m / 2, CFG.get("foot_band_top_y", 0.001), 0],
                        [W_m / 2, Y_DESK, 0], [-W_m / 2, Y_DESK, 0]], np.float32)
        cv2.fillConvexPoly(fb, orig_project(fi_src, fb3).astype(np.int32), 1)
        fband = fb.astype(np.float32)
    return alpha, fband


def viewport_src_bbox_4k(H_1080, img4_wh, margin_px1080=60):
    Hinv = np.linalg.inv(H_1080)
    vp = np.array([[0, 0], [1920, 0], [1920, 1080], [0, 1080]], dtype=np.float64).reshape(-1, 1, 2)
    back = cv2.perspectiveTransform(vp.astype(np.float32), Hinv.astype(np.float32)).reshape(-1, 2)
    x0 = max(0, int(back[:, 0].min() * 2 - margin_px1080 * 2))
    y0 = max(0, int(back[:, 1].min() * 2 - margin_px1080 * 2))
    x1 = min(img4_wh[0], int(back[:, 0].max() * 2 + margin_px1080 * 2))
    y1 = min(img4_wh[1], int(back[:, 1].max() * 2 + margin_px1080 * 2))
    return x0, y0, x1, y1


def warp_rgba_from_4k(fi_src, H_1080, alpha_1080, fband_1080=None):
    ROOT = CFG["work_dir"]
    img4 = np.asarray(Image.open(os.path.join(ROOT, "frames4k", f"f_{fi_src+1:04d}.jpg")).convert("RGB"))
    H4, W4 = img4.shape[:2]
    a4 = cv2.resize(alpha_1080, (W4, H4), interpolation=cv2.INTER_LINEAR)
    if fband_1080 is not None:
        fw4 = cv2.resize(fband_1080, (W4, H4), interpolation=cv2.INTER_LINEAR)
        lum4 = img4.astype(np.float32).mean(axis=2)
        dark_w = fw4 * np.clip((lum4 - 60.0) / 28.0, 0.0, 1.0)
        dark_w = cv2.GaussianBlur(dark_w, (0, 0), 2.0)
        col4 = dark_w[..., None] * np.array([32.0, 38.0, 46.0], np.float32)
        img4 = np.clip(img4.astype(np.float32) * (1.0 - dark_w[..., None] * 0.92) + col4, 0, 255).astype(np.uint8)
    x0, y0, x1, y1 = viewport_src_bbox_4k(H_1080, (W4, H4))
    crop_rgb = np.ascontiguousarray(img4[y0:y1, x0:x1])
    crop_a = np.ascontiguousarray(a4[y0:y1, x0:x1])
    # p1080 = 0.5 * p4 ; p4 = p_crop + (x0,y0)  =>  Hc = H_1080 @ S
    S = np.array([[0.5, 0, x0 * 0.5], [0, 0.5, y0 * 0.5], [0, 0, 1.0]])
    Hc = H_1080 @ S
    out_rgb = cv2.warpPerspective(crop_rgb, Hc, (1920, 1080), flags=cv2.INTER_LINEAR)
    out_a = cv2.warpPerspective(crop_a, Hc, (1920, 1080), flags=cv2.INTER_LINEAR)
    return out_rgb, out_a


def polyline_partial(pts, frac):
    if frac <= 0:
        return []
    pts = [tuple(map(float, p)) for p in pts]
    segs = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]
    want = sum(segs) * frac
    out = [pts[0]]
    acc = 0.0
    for i, d in enumerate(segs):
        if acc + d <= want:
            out.append(pts[i + 1])
            acc += d
        else:
            r = (want - acc) / (d + 1e-9)
            out.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * r, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * r))
            break
    return out


def ground_ring_layer(v, t_shot, fx):
    env = smoothstep(0.0, 0.55, t_shot)
    layer = np.zeros((1080, 1920, 3), np.float32)
    if env <= 0.001:
        return layer
    im = Image.new("RGB", (1920, 1080), (0, 0, 0))
    d = ImageDraw.Draw(im)
    cz = float(fx.get("ring_center_z", -0.11))
    radii = fx.get("ring_radii", [0.245, 0.272, 0.315])
    for ri, rad in enumerate(radii):
        if ri == 2:
            N = 36
            rot = t_shot * 0.35
            for k in range(N):
                if k % 3 == 0:
                    continue
                t0 = rot + 2 * math.pi * k / N
                t1 = t0 + 2 * math.pi / N * 0.72
                sub = np.linspace(t0, t1, 8)
                p3 = np.stack([rad * np.cos(sub), np.full_like(sub, CFG["Y_desk"]), cz + rad * np.sin(sub)], axis=1)
                d.line([tuple(p) for p in project_v(v, p3)], fill=(55, 195, 225), width=2)
        else:
            th = np.linspace(0, 2 * math.pi, 200)
            pts3 = np.stack([rad * np.cos(th), np.full_like(th, CFG["Y_desk"]), cz + rad * np.sin(th)], axis=1)
            uvi = [tuple(map(int, p)) for p in project_v(v, pts3)]
            d.line(uvi, fill=(40, 165, 205) if ri == 0 else (60, 205, 235), width=2 if ri == 0 else 1)
    rot = -t_shot * 0.55
    r_mid = radii[1] if len(radii) > 1 else radii[0]
    for k in range(4):
        a0 = rot + k * math.pi / 2
        sub = np.linspace(a0, a0 + math.pi / 7, 24)
        p3 = np.stack([r_mid * np.cos(sub), np.full_like(sub, CFG["Y_desk"]), cz + r_mid * np.sin(sub)], axis=1)
        d.line([tuple(p) for p in project_v(v, p3)], fill=(120, 245, 255), width=4)
    arr = np.asarray(im).astype(np.float32)
    glow = cv2.GaussianBlur(arr, (0, 0), 9.0)
    return (arr * 0.5 + glow * 0.85) / 255.0 * env


def draw_hud(v, ts, fx):
    ov = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    cp = np.array(v["corners_px"])

    p_env = smoothstep(0.0, 0.4, ts)
    if p_env > 0:
        col = (CYAN[0], CYAN[1], CYAN[2], int(205 * p_env))
        c0 = cp.mean(axis=0)
        off = (cp - c0) / np.linalg.norm(cp - c0, axis=1, keepdims=True) * 15.0
        co = cp + off
        for idx, nb1, nb2 in [(0, 1, 3), (1, 0, 2), (2, 3, 1), (3, 2, 0)]:
            corner = co[idx]
            d1 = co[nb1] - corner
            d1 /= np.linalg.norm(d1)
            d2 = co[nb2] - corner
            d2 /= np.linalg.norm(d2)
            arm = 32 * p_env
            d.line([tuple(corner), tuple(corner + d1 * arm)], fill=col, width=3)
            d.line([tuple(corner), tuple(corner + d2 * arm)], fill=col, width=3)
        tp = cp[0] + (cp[1] - cp[0]) * ((ts * 0.30) % 1.0)
        if 0 < tp[0] < 1920 and 0 < tp[1] < 1080:
            d.ellipse([tp[0] - 4, tp[1] - 4, tp[0] + 4, tp[1] + 4], fill=(210, 255, 255, int(225 * p_env)))

    placed_boxes = []
    top_mid_y = float((cp[0][1] + cp[1][1]) * 0.5)
    for it in fx.get("callouts", []):
        cx_m, cy_m = it["center"]
        hw, hh = it["half"]
        bdx, byoff = it.get("offset", [-95, -125])
        dt0 = float(it.get("delay", 0.2))
        anc = project_v(v, [[cx_m, cy_m + hh, 0]])[0]
        if not (140 <= anc[0] <= 1780 and 120 <= anc[1] <= 960):
            continue
        e = smoothstep(dt0, dt0 + 0.45, ts)
        if e <= 0:
            continue
        c_pts = project_v(v, [[cx_m - hw, cy_m + hh, 0], [cx_m + hw, cy_m + hh, 0],
                              [cx_m + hw, cy_m - hh, 0], [cx_m - hw, cy_m - hh, 0]])
        bcol = (90, 235, 255, int(215 * e))
        for k in range(4):
            pA, pB, pPrev = c_pts[k], c_pts[(k + 1) % 4], c_pts[(k - 1) % 4]
            d.line([tuple(pA), tuple(pA + (pB - pA) * 0.28)], fill=bcol, width=2)
            d.line([tuple(pA), tuple(pA + (pPrev - pA) * 0.28)], fill=bcol, width=2)

        bw, bh = 252, 60
        bx = float(anc[0]) + bdx
        by = min(float(anc[1]) - 85.0, top_mid_y + byoff)
        bx = max(60.0, min(1920 - bw - 60.0, bx))
        by = max(96.0, by)
        for _ in range(8):
            overlap = False
            for (ox, oy) in placed_boxes:
                if not (bx + bw + 16 < ox or bx > ox + bw + 16 or by + bh + 10 < oy or by > oy + bh + 10):
                    overlap = True
                    bx = bx + 36 if bx + bw + 40 < 1860 else bx - 36
                    break
            if not overlap:
                break
        placed_boxes.append((bx, by))

        if by + bh < anc[1]:
            pts = [tuple(anc), (float(anc[0]), float(by + bh + 20)), (bx + bw * 0.5, by + bh)]
        else:
            pts = [tuple(anc), (float(anc[0]), float(by - 20)), (bx + bw * 0.5, by)]
        draw_pts = polyline_partial(pts, e)
        if len(draw_pts) >= 2:
            d.line(draw_pts, fill=(110, 240, 255, int(225 * e)), width=2)
        d.ellipse([anc[0] - 3, anc[1] - 3, anc[0] + 3, anc[1] + 3], fill=(200, 255, 255, int(240 * e)))
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=5, fill=(6, 20, 34, int(188 * e)),
                            outline=(60, 205, 235, int(150 * e)), width=1)
        d.rectangle([bx, by, bx + 4, by + bh], fill=(70, 230, 255, int(210 * e)))
        d.text((bx + 15, by + 7), it["title"], font=FONTS["box_t"], fill=(225, 252, 255, int(250 * e)))
        d.text((bx + 15, by + 33), it.get("subtitle", ""), font=FONTS["box_s"], fill=(105, 215, 240, int(235 * e)))

    he = smoothstep(0.0, 0.4, ts)
    if he > 0:
        hx, hy = 64, 50
        a = int(245 * he)
        d.rectangle([hx, hy + 3, hx + 6, hy + 50], fill=(70, 230, 255, a))
        d.text((hx + 18, hy), fx.get("title", CFG.get("product_name", "PRODUCT")), font=FONTS["title"], fill=(235, 252, 255, a))
        prefix = fx.get("subtitle_prefix", CFG.get("product_model", ""))
        sub_txt = (prefix + "  |  " if prefix else "") + v["label"].split("·")[-1].strip()
        d.text((hx + 18, hy + 33), sub_txt, font=FONTS["sub"], fill=(110, 222, 245, int(235 * he)))
        d.line([(hx, hy + 62), (hx + int(380 * he), hy + 62)], fill=(70, 220, 250, int(160 * he)), width=1)

    ce = smoothstep(0.0, 0.5, ts)
    if ce > 0 and fx.get("chip"):
        cw, ch = 232, 36
        cx0, cy0 = 1920 - cw - 64, 54
        d.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + ch], radius=18,
                            fill=(6, 22, 36, int(165 * ce)), outline=(60, 205, 235, int(130 * ce)), width=1)
        pulse = 0.55 + 0.45 * math.sin(ts * 4.0)
        dx0, dy0, r = cx0 + 22, cy0 + ch / 2, 5
        d.ellipse([dx0 - r, dy0 - r, dx0 + r, dy0 + r], fill=(80, 245, 255, int(255 * pulse * ce)))
        d.text((dx0 + 16, cy0 + 9), fx["chip"], font=FONTS["chip"], fill=(200, 246, 255, int(240 * ce)))
    return ov


def shot_local_time(v):
    starts = VDATA.get("shot_starts")
    if starts:
        return v["k"] / VDATA["fps"]
    return (v["fi_v"] % VDATA["shot_len"]) / VDATA["fps"]


def render_one(fi_v, bg_folder):
    v = VDATA["frames"][fi_v]
    fi_src = v["fi_src"]
    ts = shot_local_time(v)
    fx_on = bool(CFG["fx"].get("enabled", True))
    W_m, Y_DESK = CFG["W_m"], CFG["Y_desk"]

    alpha_orig, fband_orig = clean_orig_alpha_1080(fi_src)
    src_uv = orig_project(fi_src, CORNER_OBJ).astype(np.float32)
    dst_uv = project_v(v, CORNER_OBJ).astype(np.float32)
    H_ov = cv2.getPerspectiveTransform(src_uv, dst_uv)
    fg_rgb, a = warp_rgba_from_4k(fi_src, H_ov, alpha_orig, fband_orig)
    a = np.clip(a, 0.0, 1.0)[..., None]
    m_w = (a[..., 0] > 0.5).astype(np.uint8)

    bg = np.asarray(Image.open(os.path.join(bg_folder, f"bg_{fi_v:04d}.png")).convert("RGB")).astype(np.float32)
    gx = np.arange(1920, dtype=np.float32)[None, :]
    gy = np.arange(1080, dtype=np.float32)[:, None]
    t_abs = fi_v / VDATA["fps"]

    if fx_on:
        p_im = Image.new("RGB", (1920, 1080), (0, 0, 0))
        pd = ImageDraw.Draw(p_im)
        for (x0, y0, vy, r, ph) in PARTICLES:
            yy = (y0 - vy * t_abs) % 1080
            xx = (x0 + 14.0 * math.sin(t_abs * 0.7 + ph)) % 1920
            b = 0.5 + 0.5 * math.sin(t_abs * 1.6 + ph)
            c = int(85 + 100 * b)
            pd.ellipse([xx - r, yy - r, xx + r, yy + r], fill=(int(c * 0.35), int(c * 0.9), c))
        bg += np.asarray(p_im.filter(ImageFilter.GaussianBlur(2.5))).astype(np.float32) * 0.38
        bg += ground_ring_layer(v, ts, CFG["fx"]) * 255.0

    # planar mirror reflection about Y=Y_DESK
    ref3 = CORNER_OBJ.copy()
    ref3[:, 1] = 2.0 * Y_DESK - CORNER_OBJ[:, 1]
    H_ref = cv2.getPerspectiveTransform(src_uv, project_v(v, ref3).astype(np.float32))
    ref_rgb, ref_a = warp_rgba_from_4k(fi_src, H_ref, alpha_orig, fband_orig)
    ref_a = np.clip(ref_a, 0.0, 1.0)

    line_pts = project_v(v, np.array([[-W_m, Y_DESK, 0], [W_m, Y_DESK, 0]]))
    kx = (line_pts[1, 1] - line_pts[0, 1]) / (line_pts[1, 0] - line_pts[0, 0] + 1e-6)
    y_desk_x = line_pts[0, 1] + kx * (gx - line_pts[0, 0])
    dy_below = gy - y_desk_x
    below_mask = np.clip((dy_below - 1.0) / 4.0, 0.0, 1.0)
    cols_a = np.where(a[..., 0].max(axis=0) > 0.3)[0]
    if len(cols_a) > 10:
        xL, xR = int(cols_a.min()), int(cols_a.max())
        lat = np.clip((gx - (xL - 6)) / 22.0, 0, 1) * np.clip(((xR + 6) - gx) / 22.0, 0, 1)
    else:
        lat = np.zeros((1, 1920), np.float32)
    not_prod = np.clip((0.5 - a[..., 0]) * 4.0, 0.0, 1.0)
    ref_fade = np.exp(-np.maximum(dy_below, 0) / 58.0)
    eff_ra = np.clip(ref_a * below_mask * lat * ref_fade * 0.50 * not_prod, 0.0, 0.42)
    ref_blur = cv2.GaussianBlur(ref_rgb, (0, 0), 2.2)
    bg = bg * (1.0 - eff_ra[..., None] * 0.55) + ref_blur * eff_ra[..., None] * 1.15

    # two-scale contact shadow under warped bottom contour
    W = 1920
    y_bot = np.full(W, np.nan, dtype=np.float32)
    for x in range(W):
        ys = np.where(a[:, x, 0] > 0.5)[0]
        if len(ys) > 30:
            y_bot[x] = float(ys.max())
    xs_valid = np.where(~np.isnan(y_bot))[0]
    shadow_d = np.zeros((1080, W), np.float32)
    if len(xs_valid) > 10:
        all_x = np.arange(xs_valid.min(), xs_valid.max() + 1)
        yb_sm = cv2.GaussianBlur(np.interp(all_x, xs_valid, y_bot[xs_valid]).reshape(1, -1), (1, 0), 10.0).ravel()
        yb_full = np.full(W, -9999.0, dtype=np.float32)
        yb_full[all_x] = yb_sm
        dy = gy - yb_full[None, :]
        ef = np.clip((all_x - (xs_valid.min() - 3)) / 22.0, 0, 1) * np.clip(((xs_valid.max() + 3) - all_x) / 22.0, 0, 1)
        ef_full = np.zeros(W, np.float32)
        ef_full[all_x] = ef
        tight = np.minimum(0.62, np.exp(-np.maximum(dy, 0) / 6.0) * 0.52 + np.exp(-np.maximum(dy, 0) / 20.0) * 0.18)
        tight = tight * ((dy >= -1.5) & (dy < 55.0)).astype(np.float32) * ef_full[None, :] * (1.0 - m_w.astype(np.float32))
        broad_base = (np.exp(-np.maximum(dy, 0) / 38.0) * (dy >= -4.0).astype(np.float32) * ef_full[None, :]).astype(np.float32)
        broad = cv2.GaussianBlur(broad_base, (0, 0), 22.0) * 0.22 * (1.0 - m_w.astype(np.float32))
        shadow_d = np.clip(tight + broad, 0.0, 0.78)
    bg = bg * (1.0 - shadow_d[..., None])

    # cool grade: neutral-cool on front panel, colder blue on top lid
    f = fg_rgb.astype(np.float32) / 255.0
    tp_pts = project_v(v, np.array([[-W_m, CFG["H_m"], 0], [W_m, CFG["H_m"], 0]]))
    kt = (tp_pts[1, 1] - tp_pts[0, 1]) / (tp_pts[1, 0] - tp_pts[0, 0] + 1e-6)
    y_top_x = tp_pts[0, 1] + kt * (gx - tp_pts[0, 0])
    lid_w = np.clip(((y_top_x - gy) - 3.0) / 14.0, 0.0, 1.0)
    grade = np.array([0.88, 0.99, 1.10], np.float32) * (1 - lid_w[..., None]) + np.array([0.74, 0.90, 1.12], np.float32) * lid_w[..., None]
    fg = np.clip((np.clip(f, 0, 1) ** 1.05) * grade, 0, 1) * 255.0
    fg += (np.exp(-0.5 * ((gy - y_top_x) / 2.4) ** 2) * a[..., 0] * 0.10)[..., None] * np.array([110.0, 225.0, 255.0], np.float32)

    dil = cv2.dilate(m_w, np.ones((15, 15), np.uint8), iterations=1).astype(np.float32)
    bg += (cv2.GaussianBlur(dil, (0, 0), 13.0) * (1.0 - a[..., 0]))[..., None] * np.array([35.0, 170.0, 240.0], np.float32) * 0.19
    comp = bg * (1.0 - a) + fg * a

    if fx_on and 0.05 <= ts <= 1.75:
        sp = ts / 1.7
        cp = np.array(v["corners_px"])
        uvec = cp[1] - cp[0]
        n_along = uvec / np.linalg.norm(uvec)
        s_coord = ((gx - cp[0][0]) * n_along[0] + (gy - cp[0][1]) * n_along[1]) / np.linalg.norm(uvec)
        sheen = np.exp(-0.5 * ((s_coord - (-0.15 + 1.30 * sp)) / 0.05) ** 2)
        comp += (sheen * a[..., 0] * 0.11 * math.sin(math.pi * sp))[..., None] * np.array([110.0, 235.0, 255.0], np.float32)

    im = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8))
    if fx_on:
        im = Image.alpha_composite(im.convert("RGBA"), draw_hud(v, ts, CFG["fx"])).convert("RGB")
    return im


def _work(args_tuple):
    fi_v, bg_folder, out_dir, overwrite = args_tuple
    path = os.path.join(out_dir, f"c_{fi_v:04d}.png")
    if overwrite or not os.path.exists(path):
        render_one(fi_v, bg_folder).save(path)
    return fi_v


def main():
    global CFG
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--workers", type=int, default=14)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--only", default=None, help="comma-separated fi_v list to re-render specific frames only")
    args = ap.parse_args()
    init_worker(args.config)

    if args.only:
        out_dir = args.out_dir or os.path.join(CFG["work_dir"], "comp_v")
        bg_dir = os.path.join(CFG["work_dir"], "bg_v")
        fis = [int(x) for x in args.only.split(",")]
        os.makedirs(out_dir, exist_ok=True)
        with mp.Pool(min(args.workers, max(1, len(fis)))) as pool:
            pool.map(_work, [(fi, bg_dir, out_dir, True) for fi in fis])
        print("rendered only", fis, "to", out_dir)
        return

    if args.preview:
        out_dir = args.out_dir or os.path.join(CFG["work_dir"], "comp_v_prev")
        bg_dir = os.path.join(CFG["work_dir"], "bg_v_prev")
        fis = [int(round(x)) for x in [0.08, 0.25, 0.42, 0.58, 0.75, 0.93]]
        fis = sorted(set(min(len(VDATA["frames"]) - 1, int(x * len(VDATA["frames"]))) for x in fis))
    else:
        out_dir = args.out_dir or os.path.join(CFG["work_dir"], "comp_v")
        bg_dir = os.path.join(CFG["work_dir"], "bg_v")
        fis = list(range(len(VDATA["frames"])))
    os.makedirs(out_dir, exist_ok=True)

    with mp.Pool(min(args.workers, max(1, len(fis)))) as pool:
        for i, _ in enumerate(pool.imap_unordered(_work, [(fi, bg_dir, out_dir, args.overwrite or args.preview) for fi in fis])):
            if (i + 1) % 48 == 0 or i + 1 == len(fis):
                print(f"comp {i + 1}/{len(fis)}", flush=True)

    if args.preview:
        # contact sheet (3x2) + desk-contact strip zoom of 3 representative frames
        sheet = Image.new("RGB", (1920, 1080), (8, 12, 20))
        for i, fi in enumerate(fis[:6]):
            im = Image.open(os.path.join(out_dir, f"c_{fi:04d}.png"))
            t_im = im.resize((640, 360), Image.LANCZOS)
            d = ImageDraw.Draw(t_im)
            d.rectangle([0, 0, 250, 22], fill=(0, 0, 0))
            d.text((5, 4), f"Shot {VDATA['frames'][fi]['shot']+1} t={shot_local_time(VDATA['frames'][fi]):.2f}s", fill=(0, 255, 220))
            sheet.paste(t_im, ((i % 3) * 640, (i // 3) * 360))
        sheet.save(os.path.join(out_dir, "preview_sheet_6.jpg"), quality=94)
        bz = Image.new("RGB", (1800, 200), (0, 0, 0))
        pick = [fis[0], fis[len(fis) // 2], fis[-1]]
        for i, fi in enumerate(pick):
            im = Image.open(os.path.join(out_dir, f"c_{fi:04d}.png"))
            yb = int(VDATA["frames"][fi]["corners_px"][2][1])
            y0c = max(0, min(880, yb - 70))
            bz.paste(im.crop((160, y0c, 1060, y0c + 150)).resize((600, 100)), (i * 600, 0))
            bz.paste(im.crop((860, y0c, 1760, y0c + 150)).resize((600, 100)), (i * 600, 100))
        bz.save(os.path.join(out_dir, "foot_zoom.jpg"), quality=95)
    print("composite done ->", out_dir)


if __name__ == "__main__":
    main()
