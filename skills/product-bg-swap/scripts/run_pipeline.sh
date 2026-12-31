#!/usr/bin/env bash
# End-to-end orchestration on the GPU render host.
# Usage:
#   bash run_pipeline.sh --config /path/config.json [--preview] [--split] [--stage all|inspect|sam2|track|plan|bg|compose|encode]
# Optional env overrides:
#   BLENDER=/path/to/blender  VENV_PY=/path/to/sam2/venv/bin/python  FFMPEG=/usr/bin/ffmpeg  SPLIT_NAMES=name1,name2
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CFG=""
STAGE="all"
PREVIEW=0
DO_SPLIT=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --config) CFG="$2"; shift 2 ;;
    --stage) STAGE="$2"; shift 2 ;;
    --preview) PREVIEW=1; shift ;;
    --split) DO_SPLIT=1; shift ;;
    *) echo "unknown arg $1" >&2; exit 1 ;;
  esac
done
[[ -n "$CFG" ]] || { echo "need --config"; exit 1; }

BLENDER="${BLENDER:-$(command -v blender)}"
VENV_PY="${VENV_PY:-$HOME/venvs/sam2/bin/python}"
FFMPEG="${FFMPEG:-$(command -v ffmpeg || echo /usr/bin/ffmpeg)}"

# Validate config up-front (also resolves relative backdrop image to an absolute path for Blender)
ROOT=$(python3 -c "import sys; sys.path.insert(0, '$SCRIPT_DIR'); from config import load_config; c=load_config(sys.argv[1]); print(c['work_dir'])" "$CFG")
mkdir -p "$ROOT"
RCFG="$CFG"
PY3="${VENV_PY}"

run_stage() { [[ "$STAGE" == "all" || "$STAGE" == "$1" ]]; }

if [[ $PREVIEW -eq 1 ]]; then
  run_stage plan && python3 "$SCRIPT_DIR/make_virtual_plan.py" --config "$RCFG"
  "$BLENDER" -b --python "$SCRIPT_DIR/render_bg.py" -- --config "$RCFG" --preview
  "$PY3" "$SCRIPT_DIR/compose.py" --config "$RCFG" --preview
  echo "PREVIEW_READY: $ROOT/comp_v_prev/preview_sheet_6.jpg and foot_zoom.jpg"
  exit 0
fi

run_stage inspect && python3 "$SCRIPT_DIR/inspect_source.py" --config "$RCFG"
run_stage sam2 && "$PY3" "$SCRIPT_DIR/run_sam2.py" --config "$RCFG"
run_stage track && "$PY3" "$SCRIPT_DIR/track_pose.py" --config "$RCFG"
run_stage plan && python3 "$SCRIPT_DIR/make_virtual_plan.py" --config "$RCFG"
run_stage bg && "$BLENDER" -b --python "$SCRIPT_DIR/render_bg.py" -- --config "$RCFG"
run_stage compose && "$PY3" "$SCRIPT_DIR/compose.py" --config "$RCFG" --out-dir "$ROOT/comp_v"

if run_stage encode; then
  N=$(ls "$ROOT"/comp_v/c_*.png | wc -l)
  read -r DUR RATE STEP VID <<< "$(python3 - "$RCFG" "$N" <<'EOF'
import json, sys
c = json.load(open(sys.argv[1]))
n = int(sys.argv[2])
fps = c["fps"]
rate = "60000/1001" if abs(fps - 60000 / 1001) < 0.01 else f"{fps:.6f}"
step = max(1, n // 9)
print(f"{n / fps:.6f}", rate, step, c["video_path"])
EOF
)"
  OUT="$ROOT/product_bg_swap_${N}f.mp4"
  "$FFMPEG" -y -v error -framerate "$RATE" -i "$ROOT/comp_v/c_%04d.png" -i "$VID" -t "$DUR" \
    -map 0:v:0 -map "1:a:0?" -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -profile:v high -r "$RATE" \
    -c:a aac -b:a 192k -movflags +faststart "$OUT"
  "$FFMPEG" -y -v error -i "$OUT" -vf "select='not(mod(n\,$STEP))',scale=640:360,tile=3x3" -frames:v 1 "$ROOT/qa_9.jpg"
  echo "FINAL_VIDEO=$OUT"
  if [[ $DO_SPLIT -eq 1 ]]; then
    SPLIT_PY=(--cams "$ROOT/virtual_cams.json")
    if [[ -n "${SPLIT_NAMES:-}" ]]; then SPLIT_PY+=(--names "$SPLIT_NAMES"); fi
    python3 "$SCRIPT_DIR/split_shots.py" --video "$OUT" --out-dir "$ROOT/split_shots" \
      --ffmpeg "$FFMPEG" "${SPLIT_PY[@]}"
  fi
fi
