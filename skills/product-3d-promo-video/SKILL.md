---
name: product-3d-promo-video
description: This skill should be used when producing a 3D product promo video from a product model/photos end to end — modeling/CAD cleanup, Blender GPU rendering on a remote render machine, camera-shot design, UI screen/LED/physical-detail accuracy, 2D compositing (tech background, light sweep, seamless ending), ffmpeg GPU assembly, QA, and delivery (segments, contact sheet, handoff kit). Trigger on Noxcom/光开关/产品宣传片/3D产品视频/Blender渲染/运镜/片尾预览/UI展示/渲染机, or when the user asks to add/modify shots, lighting, LEDs, UI screens, transitions, endings, or split/assemble segments for a 3D product film.
agent_created: true
---

# Product 3D Promo Video (Blender + 2D Composite + GPU Assembly)

## Purpose

Build a photoreal 3D product film from a CAD/GLB model + UI images + real-photo references, using a remote GPU render machine (Blender Cycles/OptiX), Python 2D compositing (numpy + Pillow), and ffmpeg NVENC assembly. The bundled scripts are the reference implementation of the Noxcom 8-channel optical switch film (final **v18: 1920×1080, 60 fps, 2400 frames, 40.0 s**), adaptable to other products and application scenes.

## When to Use

- User wants a product promo video / application-scene video rendered from a 3D model (GLB/STEP), or wants to modify an existing 3D product film (shots, camera moves, timing, UI, LEDs, lighting, transitions, ending, delivery cuts).
- User asks for 分段片段、流程帧、交付包、渲染机调用文档, or for turning a completed film workflow into a reusable production pipeline.
- Keywords: 产品宣传片、3D产品视频、光开关、Noxcom、Blender 渲染、机位/运镜、界面1-1、RUN/STANDBY/FAULT 指示灯、片尾预览、光扫、倒放、分段、流程帧、渲染机。

## Non-Negotiables (from user conventions)

1. **Server is source of truth**: scripts/assets on the render machine (`~/render_bundle`) are authoritative; sync local copies after edits, never overwrite remote blindly.
2. **Backup before any big change**: create `backup/YYYYMMDD-HHMM-before-<change>/` on the render machine and copy the current final as `out/..._backup.mp4` + local backup; keep rollback paths in the reply.
3. **Ask when direction is unclear**; do not silently choose major visual changes.
4. **Preview frames before long renders**: render 2–6 still/50% frames, show them, get confirmation, then run full renders.
5. **Verify with evidence**: ffprobe (frames/duration/fps), full decode (`-f null -` → `DECODE_OK`), `blackdetect` (`NO_BLACK_AFTER_INTRO`), key-frame contact sheets, and boundary/cut checks. Never trust an assembly script without checking the frames at each segment boundary (trim indices are easy to get wrong).

## Core Procedure (S0–S8)

- **S0 Scope & assets**: confirm deliverable spec (resolution/fps/duration, no audio/text unless asked), collect GLB model, UI screenshots, real photos, reference video slices, background images, HDRI. Test remote GPU/Blender/ffmpeg NVENC availability first.
- **S1 Shot list**: one row per shot: name, start–end time, duration, camera start/end position + target + lens, easing, source clip/frames, on-screen state (UI page, LED state, light sweep). Keep close-up moves slow with cosine ease `u=0.5-0.5*cos(pi*t)`; no whip-pans; motion blur off (`MV_NOBLUR=1`).
- **S2 Model/material detail**: assign PBR materials by object-name branch (steel/black enclosure/green caps/white silkscreen/gloss screen emissive); rebuild inaccurate ports as parameterized geometry if needed; verify LED states (see below); keep the model's real-world coordinates (meters, front = −Y, rear = +Y, +Z up).
- **S3 Quick checks**: `--preview --frame N` (50%, low samples) or `--frame N` full-res single still; inspect composition, contours, UI, LEDs, and light position.
- **S4 GPU render (segmented)**: run Blender headless with `-- --gpu`; use `SEGMENT=a-b`, `MASK=1` for silhouette passes, frame-specific scripts for 4K transparent stills. Launch long renders in background and poll file counts (do not block indefinitely); serialize heavy GPU jobs.
- **S5 2D post-processing**: beams (`make_scan_beams.py`), ending composite with dissolve/reflection/sweep (`make_end_comp.py`), UI tilt showcase (`make_ui_tilt.py`), opening animation (`make_open_frames.py` + `make_boot_frames.py`). Use 4K still supersampling for crisp products; avoid 24→60 fps RGBA blending that causes ghosting (use single high-res still + 2D scale).
- **S6 ffmpeg assembly**: convert 24/30 fps PNG sequences to 60 fps with `fps=60`, encode with `h264_nvenc -preset p6 -rc vbr -cq 17 -b:v 0 -pix_fmt yuv420p -movflags +faststart`; concat with `filter_complex`; remember `-frames:v` limits OUTPUT frames.
- **S7 QA**: ffprobe + decode + blackdetect + contact-sheet inspection of every segment and cut; check UI page, LED states, beam location, and that no clip is duplicated/missing (compare final against a concat of the 8 correct master clips).
- **S8 Delivery**: produce ordered segment clips (01–NN), full final, one-page flow contact sheet, preview stills, handoff README/interface doc, and daily report (2 bullets ≤50 chars, problem+solution); never put the SSH private key in a public repo/package.

## Reference Film: Noxcom v18 (40.0 s / 2400 f @60)

| # | Time (s) | Dur | Shot | Key implementation |
|---|---|---|---|---|
| 1 | 0.00–4.50 | 270f | Opening overview: fade from black, slow push, boot logo on screen, 58° product-only light sweep | `make_boot_frames.py` + `make_open_frames.py` → `open_shot_60fps.mp4` |
| 2 | 4.50–10.50 | 360f | Interface scan v6: starts at top contour with empty background above → pans down → ends at bottom contour with empty background below; left edge in frame; beam sweeps right-side green OUT1–8 ports; only RUN green LED lit | `front_scan.py` (144f@24, `SEGMENT=1-144`, `MASK=1`) + `make_scan_beams.py` |
| 3 | 10.50–18.50 | 480f | Reverse clip with pauses: 1.0 s hold on front + 6.0 s reversed orbit (front→rear) + 1.0 s hold on rear | ffmpeg `trim`+`reverse`+`tpad` (see references) |
| 4 | 18.50–22.00 | 210f | Power-area close-up: far→near, includes bottom-right body contour + desk | `rear_v10.py` shot1 (105f@30 → 60fps) |
| 5 | 22.00–26.50 | 270f | LAN + USB Type-B + Trigger close-up: near→far, includes Trigger + bottom-left contour + desk | `rear_v10.py` shot2 (135f@30 → 60fps, lens 80, pulled back) |
| 6 | 26.50–30.50 | 240f | UI showcase: tech PCB-grid background, 3 tilted floating UI panels (界面1-1 → 界面3 → 界面2), slow push/rotation with slide transitions | `make_ui_tilt.py` → `noxcom_ui_show_60fps.mp4` |
| 7 | 30.50–36.50 | 360f | 180° orbit: rear→front, 6.0 s, screen UI = 界面1-1, RUN green LED lit | `orbit_v9b.py` (`SEGMENT=433-576`, `--gpu --orbit`) |
| 8 | 36.50–40.00 | 210f | Ending front preview: 4K transparent still → ~43% frame width, aligned dissolve from orbit last frame into blue tech background, reflection/contact shadow/halo, product-only light sweep 0.95–3.30 s | `front_end.py --frame 1` + `make_end_comp.py` |

Exact camera keys, ffmpeg commands and parameters live in `references/pipeline-v18.md`.

## Hard-Won Rules (avoid repeating mistakes)

- **Orbit flag**: `orbit_v9b.py` must be run with `-- --gpu --orbit`; without `--orbit` camera keys are not generated and the shot stays on the rear view. Log must show `SEGMENTED+ORBIT end_frame 576` and `UI still`.
- **Screen UI override**: legacy scripts load `ui_seq/ui_anim.mp4` or `ui_seq/ui_0001.png` before the still texture. `front_scan.py`, `front_end.py`, `orbit_v9b.py` disable those branches (`if False:`) so `UI_TEX` (界面1-1 / scan variant) is used. Verify log says `UI still`.
- **LED semantics**: front lower-left has three LEDs: `led_standby` (amber, left), `led_run` (green, middle), `led_fault` (red, right). In running state **only `led_run` is lit** (Emission Strength 8.0, color `(0.008,1.0,0.035)`); the other two are unlit colored lenses (amber/red base, emission 0). Blocks are inserted before `scene.frame_set(scene.frame_start)` in the three Blender scripts.
- **Scan framing**: do not show the whole product at once. Start frame must include top contour + empty background above (bottom edge outside frame); end frame must include bottom contour + empty background below (top edge outside). Keep left body edge in frame and center horizontally between port block and left edge. Keep beam on the right-side green ports: `SLOPE=-0.28`, `BEAM_LEN=120`, sweep `top-0.05*span → bot+0.05*span`, anchored by per-frame `scan_probe.json`.
- **Ending dissolve**: end clip starts pixel-identical to orbit last frame; dissolve with product held at orbit pose (w=1082, base=947) so no double-edge ghost; after dissolve pull back to preview pose (w=820, base=748); add 4K supersample, reflection, tight+broad contact shadows, halo, cool grade, and product-only sweep (PHI 58°, U 640→1620, SIG 62, 0.95–3.30 s).
- **ffmpeg `-frames:v`** limits **output** frames: for 30 fps source converted to 60 fps, write 210/270 not 105/135.
- **Trim errors in assembly scripts**: when assembling from an earlier final, verify segment start/end frame indices against that version's actual timeline; a wrong trim silently duplicates/omits a segment. Always inspect the contact sheet / segment boundaries and, when possible, compare final MD5 with concat of the correct master clips.
- **`pkill -f "script.py"`** can kill the SSH command itself; use `pkill -x blender` or PID.
- **Output frame rates**: 24→60 fps and 30→60 fps are frame-duplication conversions, not true 60 fps capture; label them honestly.

## Bundled Resources

- `scripts/front_scan.py` — Blender: front interface scan (v6 camera, `SEGMENT`, `MASK`, `--frame/--preview`, `_LED`, writes `scan_probe.json`).
- `scripts/front_end.py` — Blender: single 4K RGBA transparent still (`--frame 1` → `preview/preview_0001.png`) for the ending composite.
- `scripts/orbit_v9b.py` — Blender: 180° orbit (6.0 s, frames 433–576, needs `--orbit`).
- `scripts/rear_v10.py` — Blender: rear close-ups, 30 fps, frames 1–105 power / 106–240 LAN+USB+Trigger; `ONLY_RANGE=a-b` to render part.
- `scripts/make_scan_beams.py` — 2D: add green-port-bound beam to scan frames.
- `scripts/make_end_comp.py` — 2D: ending dissolve/reflection/shadow/halo/light sweep (210 frames).
- `scripts/make_ui_tilt.py` — 2D: UI showcase with tech background and 3 tilted panels.
- `scripts/make_open_frames.py`, `scripts/make_boot_frames.py` — 2D: opening overview + boot animation frames.
- `scripts/assemble_final_v18.sh` — ffmpeg: direct 8-clip concat to final 40.0 s (NVENC cq17).
- `references/pipeline-v18.md` — full v18 timeline, camera keys, ffmpeg templates, file layout, render machine interface.
- `references/model-and-camera-spec.md` — model coordinate bounds, screen/port/LED coordinates, lighting/material table, framing/check formulas.
- `references/history-iterations.md` — v9→v18 evolution, requirement changes and pitfalls.
- `references/render-machine-delivery.md` — SSH/Blender/ffmpeg interface template, QA and delivery package conventions.
- `assets/flow_contact_sheet_21frames.jpg` — 21-frame storyboard contact sheet of the final film; `assets/led_status_closeup.png` — LED state reference.

## New Product / New Scene Adaptation

1. Replace `assets/optical_switch_v9.glb` + `assets/studio_small_09_1k.hdr` + `ui/*` textures; keep folder layout `{assets,ui}` beside the scripts.
2. Rewrite `CAM_KEYS` (format `(frame, V(x,y,z), V(tx,ty,tz), lens_mm)`) for the new model's bounding box; keep slow cosine/Bézier easing for close-ups and LINEAR per-frame keys for constant-speed orbits.
3. For transparent composites, follow `front_end.py`: `film_transparent=True`, `RGBA`, hide floor, render single 4K frame (not 24→60 blending).
4. For new UI screens create `screen_ui_p1/p2/p3.jpg` beside `make_ui_tilt.py`; for a new background replace `end_bg_1080.png` and re-tune `end_bg` line/reflection anchors in `make_end_comp.py`.
5. Run preview stills → confirm with user → full render → 2D composite → ffmpeg assemble → QA → split segments + contact sheet + handoff docs + daily report.
