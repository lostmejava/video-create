# Render Machine Interface, QA & Delivery Conventions

> Replace `<RENDER_HOST>`, `<RENDER_USER>`, `<PORT>`, `<KEY_PATH>` with your own machine values. **Never commit the private key or machine credentials to a public repo.**

## 1. Render machine interface

| Item | Value / template |
|---|---|
| Access | `ssh -i <KEY_PATH> -p <PORT> <RENDER_USER>@<RENDER_HOST>` (LAN/VPN only) |
| Working dir | `~/render_bundle` |
| Blender | `~/tools/blender-4.5.18-linux-x64/blender` (4.5.x LTS, headless `-b`, GPU via `-- --gpu`) |
| FFmpeg/FFprobe | `/usr/bin/ffmpeg`, `/usr/bin/ffprobe` (NVENC works on RTX class GPU; test `testsrc2` first) |
| Python (2D post) | local or any machine with Python 3 + `numpy` + `Pillow`; ffmpeg can also run on render machine |
| Layout | `assets/optical_switch_v9.glb`, `assets/studio_small_09_1k.hdr`, `ui/{screen_ui_new.jpg,screen_ui_scan.png,...}`, scripts at root, outputs `frames_scan/`, `frames_scan_mask/`, `frames_v9/`, `v10/`, `preview/`, `ui_seq/`, `out/`, `backup/` |

## 2. Blender script parameter summary

Common: `OUT = dirname(__file__)`; env `MV_LSCALE=0.10`, `MV_FRONT=1.0`, `MV_NOBLUR=1`; always `-- --gpu`.

| Script | Purpose | Env / flags | Output | Approx time (RTX class) |
|---|---|---|---|---|
| `front_scan.py` | Scan v6, 24 fps, frames 1–144 | `SEGMENT=1-144`; `MASK=1` silhouette pass; `--frame N` full still; `--preview --frame N` low-res | `frames_scan/segment_1_144_####.png`, `frames_scan_mask/mask_####.png`, `scan_probe.json` | 144 f ≈ 12–13 min; mask ≈ 1–2 min |
| `front_end.py` | Ending 4K RGBA still, static pose | `SEGMENT=1-1`, `--frame 1` | `preview/preview_0001.png` (3840×2160 RGBA) | ≈ 30–60 s |
| `orbit_v9b.py` | 180° orbit 6.0 s, 24 fps, frames 433–576 | **`--orbit` required**; `SEGMENT=433-576` | `frames_v9/segment_433_576_####.png` | 144 f ≈ 11–12 min |
| `rear_v10.py` | Power + LAN/USB/Trigger close-ups, 30 fps, frames 1–240 | `--gpu`; `ONLY_RANGE=106-240`; `--check` previews | `v10/shot_0001..0240.png` | 240 f ≈ 13 min |

Log checks: `front_scan` ends with `RENDER_DONE` / mask `MASK_DONE`; `front_end` writes `UI still`; `orbit_v9b` must print `SEGMENTED+ORBIT end_frame 576` and `UI still`.

## 3. ffmpeg templates (run on render machine)

```bash
F=/usr/bin/ffmpeg
ENC="-c:v h264_nvenc -preset p6 -rc vbr -cq 17 -b:v 0 -pix_fmt yuv420p -movflags +faststart"

# 24fps scan/opening → 60fps clip (144→360 f; 270→keep 270 frames at 60)
$F -y -framerate 24 -start_number 1 -i ui_seq/scan_v6/scan_%04d.png -frames:v 360 \
   -vf "fps=60,scale=1920:1080:flags=lanczos,format=yuv420p" $ENC out/noxcom_front_scan_v6_60fps.mp4
# orbit frames 144 @24 → 360 f @60
$F -y -framerate 24 -start_number 433 -i frames_v9/segment_433_576_%04d.png -frames:v 360 \
   -vf "fps=60:round=near,scale=1920:1080:flags=lanczos,format=yuv420p" $ENC out/orbit_60_v9c_nvenc.mp4
# rear 30fps → 60fps (210/270 OUTPUT frames)
$F -y -framerate 30 -start_number 1   -i v10/shot_%04d.png -frames:v 210 \
   -vf "fps=60,scale=1920:1080:flags=lanczos,format=yuv420p" $ENC out/Power_Switch_Grille_v10.mp4
$F -y -framerate 30 -start_number 106 -i v10/shot_%04d.png -frames:v 270 \
   -vf "fps=60,scale=1920:1080:flags=lanczos,format=yuv420p" $ENC out/LAN_USB_Trigger_v10.mp4
# 60fps PNG sequences (ending 210, UI 240, open 270)
$F -y -framerate 60 -start_number 1 -i ui_seq/end/end_%04d.png -frames:v 210 -vf format=yuv420p $ENC out/noxcom_end_preview_60fps.mp4
# Reverse + 1s holds (from v15 master frames 1435–1795)
$F -y -i out/noxcom_full_final_1080p60_prerev_backup.mp4 -filter_complex \
"[0:v]trim=start_frame=1435:end_frame=1795,setpts=PTS-STARTPTS,reverse,setpts=PTS-STARTPTS,\
tpad=start_duration=1:start_mode=clone:stop_duration=1:stop_mode=clone,fps=60,format=yuv420p[o]" \
-map "[o]" $ENC out/noxcom_orbit_rev_pause_60fps.mp4
# Final concat of 8 clips (see assemble_final_v18.sh)
$F -y -i out/open_shot_60fps.mp4 -i out/noxcom_front_scan_v6_60fps.mp4 -i out/noxcom_orbit_rev_pause_60fps.mp4 \
   -i out/Power_Switch_Grille_v10.mp4 -i out/LAN_USB_Trigger_v10.mp4 -i out/noxcom_ui_show_60fps.mp4 \
   -i out/orbit_60_v9c_nvenc.mp4 -i out/noxcom_end_preview_60fps.mp4 \
   -filter_complex "[0:v][1:v][2:v][3:v][4:v][5:v][6:v][7:v]concat=n=8:v=1:a=0,fps=60,format=yuv420p[out]" \
   -map "[out]" $ENC out/noxcom_full_final_1080p60.mp4
```

## 4. QA checklist (must all pass)

```bash
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,r_frame_rate,nb_frames,duration -of csv=p=0 out/noxcom_full_final_1080p60.mp4
# expect h264,1920,1080,60/1,2400,40.000000
ffmpeg -v error -i out/noxcom_full_final_1080p60.mp4 -f null - && echo DECODE_OK
ffmpeg -hide_banner -ss 0.9 -i out/noxcom_full_final_1080p60.mp4 -vf "blackdetect=d=0.03:pic_th=0.97:pix_th=0.06" -an -f null - 2>&1 | grep -i black_start || echo NO_BLACK_AFTER_INTRO
```

- Extract frames at every segment boundary (e.g., 10.45/10.55, 18.45/18.55, 22.05/26.45, 30.45/30.55, 36.45/36.55) and a mid frame of each segment into one contact sheet; visually verify:
  - scan: top contour + bg above at start, bottom contour + bg below at end, beam on green ports, LEDs (RUN lit only);
  - reverse: front hold 1 s, rear hold 1 s;
  - power/LAN: correct far/near framing and contours; LAN far frame includes Trigger & bottom-left corner;
  - UI showcase present at 26.5–30.5 s (界面1‑1 → 界面3 → 界面2);
  - orbit rear→front with 界面1‑1; ending dissolve/sweep; no duplicated/missing segment.
- When possible compare final MD5 with concat of the 8 verified master clips (catches trim mistakes).

## 5. Delivery conventions

- **Segments**: `01_开场总览_v2.mp4`, `02_接口扫描_v6.mp4`, `03_倒放环绕_含前后停顿.mp4`, `04_电源区特写_v10.mp4`, `05_LAN_USB_Trigger特写_v10.mp4`, `06_UI界面展示.mp4`, `07_180度环绕.mp4`, `08_片尾正面预览.mp4` (frames sum = 2400; always 1920×1080@60 H.264).
- **Contact sheet**: single JPG, 4×6 grid of 21–24 frames covering all shots with index/time labels (e.g., 2400×2028).
- **Handoff package** (`output/`): `README_交付总说明.md`, `03_渲染机器调用说明.md`, `01_建模文件/` (GLB/STEP/STL/IGES/build123d src/vendor STEP/HDRI/textures/ui_boot), `02_渲染脚本/` (scripts + 参考输入 + README), `05_成品与预览/` (final + segments + preview stills + key sheets), `00_工具脚本/上传素材与脚本到渲染机.sh`. **Exclude private SSH key and raw private/confidential product videos from public repos.**
- **Daily report** (2 bullets, ≤50 chars each, problem + solution):
  - Example (2026-12-29): `1、扫描轮廓不全、转场生硬、指示灯不符，重调机位运镜、加前后停顿、修正灯态，衔接更顺更真实。` / `2、片尾缺光扫、后板特写景别不足，补加光扫并重制特写，完成40s成片，已交美工配字幕配音。`
- **Backup naming**: render machine `backup/YYYYMMDD-HHMM-before-<change>/`; final backups `out/..._backup.mp4`; local mirrored copies; mention rollback paths in final reply.
