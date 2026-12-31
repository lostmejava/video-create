#!/bin/bash
# v18 (fixed UI segment): direct concat of the 8 correct master clips = 2400 f / 40.0 s
set -e
cd ~/render_bundle
F=/usr/bin/ffmpeg
P=/usr/bin/ffprobe
ENC="-c:v h264_nvenc -preset p6 -rc vbr -cq 17 -b:v 0 -pix_fmt yuv420p -movflags +faststart"
# open(270) + scan_v6(360) + rev_pause(480) + power(210) + lan(270) + UI(240) + orbit_v9c(360) + end(210) = 2400 f
$F -hide_banner -loglevel error -y \
  -i out/open_shot_60fps.mp4 -i out/noxcom_front_scan_v6_60fps.mp4 -i out/noxcom_orbit_rev_pause_60fps.mp4 \
  -i out/Power_Switch_Grille_v10.mp4 -i out/LAN_USB_Trigger_v10.mp4 -i out/noxcom_ui_show_60fps.mp4 \
  -i out/orbit_60_v9c_nvenc.mp4 -i out/noxcom_end_preview_60fps.mp4 \
  -filter_complex "[0:v][1:v][2:v][3:v][4:v][5:v][6:v][7:v]concat=n=8:v=1:a=0,fps=60,format=yuv420p[out]" \
  -map "[out]" $ENC out/noxcom_full_final_1080p60.mp4
$P -v error -select_streams v:0 -show_entries stream=nb_frames,duration -of csv=p=0 out/noxcom_full_final_1080p60.mp4
$F -v error -i out/noxcom_full_final_1080p60.mp4 -f null - && echo DECODE_OK
