# v18 Final Pipeline — Timeline, Camera Keys, Commands

Final film: `noxcom_full_final_1080p60.mp4` — 1920×1080, 60 fps, **2400 frames / 40.0 s**, H.264 NVENC cq17. No audio, no burned-in titles.

## 1. Timeline & Master Clips

| # | Time (s) | Frames | Master clip / source | Renderer |
|---|---|---|---|---|
| 1 | 0.00–4.50 | 270 | `open_shot_60fps.mp4` | `make_open_frames.py` (60fps PNG seq from `open_bg.png` + `ui_boot`) |
| 2 | 4.50–10.50 | 360 | `noxcom_front_scan_v6_60fps.mp4` | `front_scan.py` 144f@24 + `make_scan_beams.py` |
| 3 | 10.50–18.50 | 480 | `noxcom_orbit_rev_pause_60fps.mp4` | ffmpeg reverse of v15 orbit + 1 s clone holds |
| 4 | 18.50–22.00 | 210 | `Power_Switch_Grille_v10.mp4` | `rear_v10.py` shot1 (105f@30) → fps=60 |
| 5 | 22.00–26.50 | 270 | `LAN_USB_Trigger_v10.mp4` | `rear_v10.py` shot2 (135f@30) → fps=60 |
| 6 | 26.50–30.50 | 240 | `noxcom_ui_show_60fps.mp4` | `make_ui_tilt.py` |
| 7 | 30.50–36.50 | 360 | `orbit_60_v9c_nvenc.mp4` | `orbit_v9b.py` 144f@24 (`--orbit`) → fps=60 |
| 8 | 36.50–40.00 | 210 | `noxcom_end_preview_60fps.mp4` | `front_end.py` 4K still + `make_end_comp.py` |

**Assembly** (`scripts/assemble_final_v18.sh`): direct concat of the 8 master clips in above order, `fps=60,format=yuv420p`, NVENC cq17. MD5 of `noxcom_full_final_1080p60.mp4` equals the merged 01–08 segment file (`c347eea60c…` at v18 fix) when inputs/settings unchanged.

## 2. Segment 1 — Opening Overview (4.5 s)

- Source image `open_bg.png` (product composited on blue tech ring background, 1920×1080).
- `make_boot_frames.py`: `logo.png` → `ui_boot/ui_boot_0001..0060.png` (glossy black screen → backlight → NOXCOM logo breathing).
- `make_open_frames.py` (270 frames @60):
  - Fade from black 0→0.85 s (frame 1 pure black).
  - Slow push around center: zoom 1.000→1.085 over 4.5 s (LANCZOS resize box).
  - Screen region (735..941, 523..641) plays `ui_boot` from 0.55 s→4.5 s with 4 px feather; cached `ui_open/boot_small.npy` (`ui_seq/open/`).
  - Tech ring energy arcs + breathing (2 s loop), two ripple rings (CX=960, CY=786, RX=787, RY=82).
  - Product-only light sweep: 58° diagonal band, `u = x·sin58 + y·cos58`, u0 from 660→1640, σ=62, band 0.34 + core 0.20, color (0.82,0.92,1.0), window `BEAM_T0=0.80–BEAM_T1=3.40`, multiplied by product silhouette mask `prod_m`.

## 3. Segment 2 — Interface Scan v6 (6.0 s, 144 f @24)

Camera keys in `front_scan.py` (`CAM_KEYS`, format `(frame, V(loc), V(tgt), lens)`):

```
(1,   V(-0.0520, -0.7200, 0.1850), V(-0.0560, -0.1810, 0.1220), 82)
(144, V(-0.0560, -0.7250, 0.1000), V(-0.0600, -0.1810, 0.0360), 82)
```

- Distance ≈0.543 m → view width 0.238 m, height 0.134 m; lens 82 mm, 1920×1080, 144 spp.
- Frame 1: upper 234 px is empty background above top contour (z=0.160 at y≈234); bottom edge z=0 outside frame (z 0.054..0.189).
- Frame 144: bottom edge z=0 at y≈824, 256 px empty background below (z −0.033..0.103). Top contour is out of frame.
- Horizontal: x ≈ −0.18..0.07 (left edge at px≈210–260 in frame); center between left edge and right port block (port columns x 0.019..0.055 → px 1627..1864).
- Screen shows `ui/screen_ui_scan.png` (界面1‑1 variant); small print note: current `front_scan.py` at right side `ui/screen_ui_scan.png`.
- `scan_probe.json`: each frame projects 8 OUT ports (x=0.026/0.048, z=0.122/0.093/0.065/0.038, y≈−0.196) and screen corners.
- Beam (`make_scan_beams.py`): `SLOPE=-0.28`, `SIG1=27`, `SIG2=90`, `HALO=0.38`, `AMP=0.58`, `BEAM_LEN=120`, `F_START=2→F_END=138`; sweep `yc = top − 0.05*span → bot + 0.05*span`; anchored to per-frame probe bbox center XC/YC; screen-blend warm white (1.00,0.975,0.93); multiply by silhouette mask `frames_scan_mask/mask_####.png`.
- Commands:
```bash
BL=/home/<user>/tools/blender-4.5.18-linux-x64/blender
cd ~/render_bundle
MV_LSCALE=0.10 MV_FRONT=1.0 MV_NOBLUR=1 SEGMENT=1-144 $BL -b -P front_scan.py -- --gpu > render_scan_v6.log 2>&1
MASK=1 MV_LSCALE=0.10 MV_FRONT=1.0 MV_NOBLUR=1 SEGMENT=1-144 $BL -b -P front_scan.py -- --gpu > render_mask_v6.log 2>&1
# local:
python3 make_scan_beams.py --in scan_frames_raw --out scan_frames_final --probe scan_probe.json --mask scan_frames_mask
```
- Outputs: `frames_scan/segment_1_144_0001..0144.png`, `frames_scan_mask/mask_0001..0144.png`, `scan_probe.json`; 144 frames ≈ 12–13 min + mask ≈ 1–2 min.

## 4. Segment 3 — Reversed Orbit with 1 s Holds (8.0 s, 480 f)

Source = v15 master `out/noxcom_full_final_1080p60_prerev_backup.mp4`, frames:
- `1435–1795` = orbit 360 f (front→rear when reversed).
- ffmpeg:
```bash
ffmpeg -y -i out/noxcom_full_final_1080p60_prerev_backup.mp4 -filter_complex \
"[0:v]trim=start_frame=1435:end_frame=1795,setpts=PTS-STARTPTS,reverse,setpts=PTS-STARTPTS,\
tpad=start_duration=1:start_mode=clone:stop_duration=1:stop_mode=clone,fps=60,format=yuv420p[o]" \
-map "[o]" -c:v h264_nvenc -preset p6 -rc vbr -cq 17 -b:v 0 -pix_fmt yuv420p -movflags +faststart out/noxcom_orbit_rev_pause_60fps.mp4
```
- Result: 60 f front hold (orbit last frame, interface 1‑1, RUN LED) + 360 f reversed orbit + 60 f rear hold = 480 f.

## 5. Segment 4–5 — Rear Close-ups (`rear_v10.py`, 30 fps → 60 fps)

Rendered as 240 frames @30fps (`v10/shot_0001..0240.png`, 48 spp, 1920×1080):

- **Shot 1 (frames 1–105 = 3.5 s) power area, far→near**:
  - `SHOT1_POS0=(-0.170,0.800,0.130)` → `SHOT1_POS1=(-0.150,0.600,0.120)`
  - `SHOT1_TGT0=(-0.070,0.180,0.050)` → `SHOT1_TGT1=(-0.060,0.180,0.060)`, lens 62
  - Far frame sees hex power plate, fan grille, bottom-right exterior corner + desk; near frame focuses power area.
- **Shot 2 (frames 106–240 = 4.5 s) LAN + USB Type-B + Trigger, near→far**:
  - `SHOT2_POS0=(0.0905,0.4535,0.066)` → `SHOT2_POS1=(0.105,0.860,0.095)`
  - `SHOT2_TGT0=(0.0585,0.1775,0.0395)` → `SHOT2_TGT1=(0.082,0.1775,0.030)`, lens 80
  - Near: three ports centered (Trigger right, USB middle, LAN left); far: Trigger fully in frame + product left edge/bottom-left corner + more desk.
- Encode:
```bash
ffmpeg -y -framerate 30 -start_number 1   -i v10/shot_%04d.png -frames:v 210 \
  -vf "fps=60,scale=1920:1080:flags=lanczos,format=yuv420p" -c:v h264_nvenc -preset p6 -rc vbr -cq 17 -b:v 0 out/Power_Switch_Grille_v10.mp4
ffmpeg -y -framerate 30 -start_number 106 -i v10/shot_%04d.png -frames:v 270 \
  -vf "fps=60,scale=1920:1080:flags=lanczos,format=yuv420p" -c:v h264_nvenc -preset p6 -rc vbr -cq 17 -b:v 0 out/LAN_USB_Trigger_v10.mp4
```
- Note `-frames:v` is the **output** cap: 210 and 270 for 60 fps.

## 6. Segment 6 — UI Showcase (`make_ui_tilt.py`, 60 fps 240 f)

- Needs `screen_ui_p1.jpg` (界面1‑1), `screen_ui_p2.jpg` (界面3 IP), `screen_ui_p3.jpg` (界面2 info) beside the script.
- Tech blue background: gradient + blueprint grid (96 px) + 28 random PCB traces with glow nodes + 4 HUD arcs bottom + 170 stars + 3 cyan light beams + vignette/grain.
- Three tilted panels (scale ~0.770–0.810, ±3.6°→2.2°, perspective warp via homography + soft offset shadow; sizes 480×272 upscaled 1920×1080 LANCZOS + UnsharpMask).
- Timeline: P1 0–1.28 s; transition 1.28–1.70 s (old slides left/shrinks, new slides in); P2 1.70–2.66 s; transition 2.66–3.08 s; P3 3.08–4.00 s.

## 7. Segment 7 — 180° Orbit (`orbit_v9b.py`, 24 fps 144 f = 6.0 s)

- Camera on ring: `orbit_pos(a) = (center.x + R·sin a, center.y − R·cos a, max_v.z + 0.14)`, `R=1.08`, `LENS=52`, `ORBIT_A0=180°`, `ORBIT_SWEEP=180°`, `ORBIT_START=433`, `ORBIT_TOTAL=143` (144 frames → last angle 360° = front).
- Keyframes every frame, LINEAR; run with `--orbit`.
```bash
SEGMENT=433-576 $BL -b -P orbit_v9b.py -- --gpu --orbit > render_orbit_v9c.log 2>&1
ffmpeg -y -framerate 24 -start_number 433 -i frames_v9/segment_433_576_%04d.png -frames:v 360 \
  -vf "fps=60:round=near,scale=1920:1080:flags=lanczos,format=yuv420p" -c:v h264_nvenc -preset p6 -rc vbr -cq 17 -b:v 0 out/orbit_60_v9c_nvenc.mp4
```
- Screen `ui/screen_ui_new.jpg` (界面1‑1), RUN LED lit; log must show `UI still`, `SEGMENTED+ORBIT end_frame 576`.

## 8. Segment 8 — Ending Front Preview (3.5 s, 210 f)

- 4K still: `front_end.py` static camera `V(0,-0.860,0.1280) → V(0,-0.050,0.085)`, lens 60, 3840×2160, 256 spp, RGBA transparent (`--frame 1` → `preview/preview_0001.png`).
- Composite `make_end_comp.py --still end_still.png --orbit orbit_last.png --bg end_bg_1080.png --out ui_end_show`:
  - Timeline: 0–0.08 s = orbit last frame (O plate); 0.08–0.85 s aligned cross-dissolve to blue stage with product at orbit pose (w=1082 px, base y=947); 0.85–1.85 s pull back to preview pose (w=820, base y=748, cx=960); 1.85–3.50 s static + 1.5% push.
  - Background zoom 1.0→1.02; blue halo (blur 55, strength +0.50); mirrored floor reflection (fade 0.42, blur 1.0); tight+broad contact shadows after halo/reflection; cool tint `(0.95,0.99,1.07)` + blue lift `(0.004,0.012,0.030)`; screen bloom.
  - Light sweep (opening look): PHI 58°, U 640→1620, SIG 62, band 0.34 + core 0.20, window 0.95–3.30 s, multiplied by product alpha.
- Encode 60fps PNG seq → `noxcom_end_preview_60fps.mp4` (210 f).

## 9. Full Assembly

```bash
bash scripts/assemble_final_v18.sh
# inputs (all in ~/render_bundle/out):
# open_shot_60fps.mp4, noxcom_front_scan_v6_60fps.mp4, noxcom_orbit_rev_pause_60fps.mp4,
# Power_Switch_Grille_v10.mp4, LAN_USB_Trigger_v10.mp4, noxcom_ui_show_60fps.mp4,
# orbit_60_v9c_nvenc.mp4, noxcom_end_preview_60fps.mp4
```
Expected ffprobe: `h264,1920,1080,60/1,2400,40.000000`; `DECODE_OK`; no black after 0.9 s.

## 10. Common Repair / Variation Recipes

- Change orbit speed: edit `ORBIT_TOTAL` (frames = ORBIT_TOTAL+1; 143→144 f = 6.0 s; 167→168 f = 7.0 s).
- Change scan framing: edit two `CAM_KEYS` in `front_scan.py` → preview frames → confirm → render 144+mask → re-run beams (probe auto-updates) → re-encode 60fps.
- Change ending preview pose: edit `PW0`, `BASE0`, `CX0`, `ORB_W/ORB_BASE` in `make_end_comp.py`.
- Replace LED state: edit `_LED` dict at bottom of `front_scan.py/front_end.py/orbit_v9b.py` before `scene.frame_set(scene.frame_start)`.
