# Iteration History — v1 → v18 (2026-12-23 → 2026-12-29)

## 1. Origin (Dec 23)

- Goal: product promo for Noxcom 8-channel optical switch (rack/bench optoelectronic instrument, body 300×350×160 mm, D>W, with handles and corner guards) from 15 multi-angle phone photos (`imge-date/`).
- Route selected: build123d parametric CAD (`optical_switch.py`, ~254 named/colored parts) → STEP/IGES/STL/GLB; remote RTX 5070 Ti machine (`<gpu-render-host>`, host SSH port 22 with key) with Blender 4.5.18 LTS (Cycles/OptiX). Rejected: ComfyUI img2video (blurry/plastic), KeyShot (no Linux), Octane (license), GPT video APIs (none).
- Early keyframes: GPU render via host SSH, not sandbox container; system `/usr/bin/ffmpeg` (6.1.1) for NVENC because user-installed newer ffmpeg rejected driver 580 (`nvenc API 13.1 required vs 13.0 found`).

## 2. v1–v9 (Dec 23–25): material/motion stabilization

- Standard view transform (AgX made it grey/blurry), exposure −0.30, motion blur off.
- Material dispatch by object name; low spec/coat + `MV_ENV=0.10` to stop lightbox mirror reflections; `MV_LSCALE=0.10`.
- Rear ports rebuilt in `rear_ports_v7.py` (IEC C14, LAN shield + 8 gold fingers + LEDs, USB Type‑B, hex power plate + red rocker ON, punched fan grille, Trigger no screws); switch press animation (−16°→+16°) existed in v7 but final v10+ uses static ON.
- Timeline trimmed to remove black transition/pull-back segments; final v9 = 23.05 s (front shots + 2×2.5 s rear closeups + 7.05 s rear→front orbit). GLB updated (new rear geometry) → `optical_switch_v9.glb`.

## 3. Dec 28: opening, scan, UI showcase, ending (v10→v15)

- **v10**: scan shot replaced by dedicated front close-up (OUT ports scan + beam) using `front_scan.py` + `make_scan_beams.py` (beam anchored to projected ports, clipped by `MASK=1` silhouette).
- **v12**: UI showcase 4.0 s (`make_ui_tilt.py`): 3 tilted floating UI panels (界面1‑1 光路切换, 界面3 IP设置, 界面2 设备信息) on a steel-blue/tech PCB background; no titles.
- **v14→v15**: ending preview 3.5 s after orbit: 4K transparent still `front_end.py` + `make_end_comp.py`: aligned dissolve from orbit last frame → blue tech background → pull-back to static preview; ground reflection/tight+broad contact shadows/blue halo/cool grade; product-only diagonal sweep added later (v17).
- **Orbit**: UI changed to 界面1‑1; `orbit_v9.py` had an animated-UI (`ui_seq/ui_anim.mp4`) branch that overrides `UI_TEX` — must set movie/sequence branches to `False` (`UI still` in log). Orbit shortened 7.05→6.0 s (`ORBIT_TOTAL=143`, 144 f, frames 433–576) and re-rendered with interface 1‑1.

## 4. Dec 29: reverse segment, better close-ups, scan v6, LED semantics (v16→v18)

- **v16 (35.0 s)**: user asked to cut the film's own 24–30 s range, reverse it and place after the interface scan, deleting whole-machine + turn shots (10.5–14.92 s). Implemented with single-pass ffmpeg `trim/split/reverse/concat`; learned ffmpeg `-frames:v` is output limit.
- **v17 (40.0 s)**:
  - Reverse clip extended to 8.0 s: 1.0 s front hold + 6.0 s reversed orbit + 1.0 s rear hold (`tpad` clone) so viewers see front and rear before/after motion.
  - Power close-up 3.5 s (`rear_v10.py` shot1, 105 f @30, far→near, shows bottom-right body contour + desk); LAN+USB+Trigger 4.5 s (135 f @30, near→far, pulled back + shifted to include Trigger and reveal left edge/bottom-left corner + more desk; lens 80). Rear clips rendered at 30 fps→60 fps to halve render time.
  - Scan pulled farther & centered between ports and left edge; beam constrained to stay on right-side green ports: `SLOPE −0.95→−0.28`, `BEAM_LEN 170→120`, sweep inside block `top−0.05span→bot+0.05span`.
  - Ending got opening-style product light sweep (58°, 0.95–3.30 s).
- **v18 (still 40.0 s, 2400 f)**: user wanted scan to NOT show everything at once — start at top contour with empty background above, pan down, end at bottom contour with empty background below. New scan v6 keys (lens 82, d≈0.543 m) + LED requirement:
  - LEDs: `led_standby` amber unlit, `led_run` green lit (running), `led_fault` red unlit — inserted `_LED` block in `front_scan/front_end/orbit_v9b`; ending 4K still & orbit (`orbit_v9c`) re-rendered so LED state and UI match; ending plate uses new orbit last frame.
  - **Assembly bug found & fixed**: v18 assembly mistakenly trimmed UI show from an earlier 35 s master's frame range on a 40 s backup (duplicated LAN, omitted UI show). Fixed by concatenating the 8 correct master clips directly (`assemble_final_v18.sh`); final MD5 == merged 01–08 clip MD5 (`c347eea60c…`). Lesson: verify boundaries and cross-check final against merged master clips.

## 5. Deliverables round (Dec 29)

- 8 ordered segments in `out/`, `out1/`, `分段片段/`; preview stills for scan v6; 21-frame single contact sheet (`流程帧_整篇_21帧.jpg`, 2400×2028) built from the corrected final; handoff package `output/` with model/CAD/scripts/render-machine interface docs (private SSH key excluded from public repo!).
- Daily report format: 2 bullets ≤50 chars each, “problem + solution”, one line per day.

## 6. Recurring pitfalls

1. `orbit_v9b.py` without `--orbit` → camera never rotates (rear view); log check `SEGMENTED+ORBIT end_frame`.
2. Old UI movie branch (`ui_seq/ui_anim.mp4` / `ui_0001.png`) silently overrides still UI; verify `UI still`.
3. `pkill -f "rear_v10.py"` killed the SSH command itself; use `pkill -x blender`.
4. Parallel Blender jobs on one GPU slow each other ~1.5–2×; serialize big renders.
5. `-frames:v` counts output frames after fps filter (30→60: 210/270).
6. ffmpeg concat demuxer list needs `file '<name>'` lines (plain filename fails).
7. Wrong frame trim silently duplicates/drops clips in final; always check per-segment boundaries/contact sheet and MD5 against merged segments.
8. Stale/cached final on other machines after fixing v18 → replace with corrected 40 s file.
9. Source files on render machine are authoritative; always backup before destructive edits.
