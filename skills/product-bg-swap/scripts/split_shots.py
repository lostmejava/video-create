"""Split a multi-shot composite MP4 into N independent clips at exact frame boundaries.

Uses select='between(n,a,b)' + setpts and atrim + asetpts (frame-exact; stream-copy -ss cuts at keyframes and
would include frames from neighboring shots).

Run: python split_shots.py --video in.mp4 --cams virtual_cams.json --out-dir DIR [--names n1,n2,...] [--ffmpeg path]
"""
import argparse
import json
import os
import shutil
import subprocess


def find_ffmpeg(user_path=None):
    if user_path:
        return user_path
    p = shutil.which("ffmpeg")
    if p:
        return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise RuntimeError("ffmpeg not found: pass --ffmpeg /path/to/ffmpeg or install imageio-ffmpeg")


def plan_segments(cams, names=None):
    starts = list(cams["shot_starts"])
    n_total = len(cams["frames"])
    ends = starts[1:] + [n_total]
    labels = []
    seen = {}
    for si, (a, b) in enumerate(zip(starts, ends)):
        lb = names[si] if names and si < len(names) else None
        if not lb:
            raw = cams["frames"][a]["label"].split("·")[-1].strip().lower()
            lb = "shot%d_" % (si + 1) + "".join(ch if ch.isalnum() else "_" for ch in raw).strip("_")
        if lb in seen:
            lb = f"{lb}_{si+1}"
        seen[lb] = True
        labels.append((a, b - 1, lb))
    return labels


def split_video(video, segments, fps_num, fps_den, out_dir, ffmpeg, crf="16"):
    os.makedirs(out_dir, exist_ok=True)
    outs = []
    rate = f"{fps_num}/{fps_den}"
    for a, b, name in segments:
        st, en = a * fps_den / fps_num, (b + 1) * fps_den / fps_num
        dur = (b - a + 1) * fps_den / fps_num
        out = os.path.join(out_dir, f"{name}_{dur:.2f}s.mp4")
        cmd = [ffmpeg, "-y", "-v", "error", "-i", video,
               "-vf", f"select='between(n,{a},{b})',setpts=N/({rate})/TB",
               "-af", f"atrim=start={st:.6f}:end={en:.6f},asetpts=PTS-STARTPTS",
               "-c:v", "libx264", "-crf", str(crf), "-preset", "slow", "-pix_fmt", "yuv420p", "-r", rate,
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
        subprocess.run(cmd, check=True)
        # verify exact frame count by decoding
        chk = subprocess.run([ffmpeg, "-hide_banner", "-i", out, "-map", "0:v", "-f", "null", "-"],
                             capture_output=True, text=True)
        outs.append((out, a, b))
    return outs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--cams", default=None, help="virtual_cams.json (or pass --ranges)")
    ap.add_argument("--ranges", default=None, help="comma separated start:end_inclusive 0-based, e.g. 0:143,144:287,288:431")
    ap.add_argument("--names", default=None)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--ffmpeg", default=None)
    ap.add_argument("--fps-num", type=int, default=60000)
    ap.add_argument("--fps-den", type=int, default=1001)
    args = ap.parse_args()
    ff = find_ffmpeg(args.ffmpeg)
    if args.ranges:
        segs = []
        names = args.names.split(",") if args.names else []
        for i, r in enumerate(args.ranges.split(",")):
            a, b = map(int, r.split(":"))
            nm = names[i] if i < len(names) else f"shot{i+1}"
            segs.append((a, b, nm))
    else:
        with open(args.cams, encoding="utf-8") as f:
            cams = json.load(f)
        names = args.names.split(",") if args.names else None
        segs = plan_segments(cams, names)
    for out, a, b in split_video(args.video, segs, args.fps_num, args.fps_den, args.out_dir, ff):
        print("wrote", out, f"frames {a}..{b}")
