#!/usr/bin/env bash
# Install SAM2 video predictor in an isolated venv on the GPU host (tested: Ubuntu + RTX 5070 Ti, torch cu128).
# Usage: bash setup_sam2.sh [HOME_DIR]
set -e
BASE_HOME="${1:-$HOME}"
mkdir -p "$BASE_HOME/venvs" "$BASE_HOME/models"
if [ ! -x "$BASE_HOME/venvs/sam2/bin/python" ]; then
  python3 -m venv --without-pip "$BASE_HOME/venvs/sam2"
  curl -sSL -m 60 https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
  "$BASE_HOME/venvs/sam2/bin/python" /tmp/get-pip.py -i https://pypi.org/simple
fi
"$BASE_HOME/venvs/sam2/bin/pip" install torch torchvision --index-url https://download.pytorch.org/whl/cu128
"$BASE_HOME/venvs/sam2/bin/pip" install numpy pillow opencv-python-headless tqdm hydra-core iopath matplotlib pycocotools

mkdir -p "$BASE_HOME/video_bg_swap"
if [ ! -d "$BASE_HOME/video_bg_swap/sam2-main" ]; then
  curl -sSL -m 180 https://codeload.github.com/facebookresearch/sam2/tar.gz/refs/heads/main -o /tmp/sam2.tar.gz
  tar -xzf /tmp/sam2.tar.gz -C "$BASE_HOME/video_bg_swap"
fi
cd "$BASE_HOME/video_bg_swap/sam2-main"
SAM2_BUILD_CUDA=0 "$BASE_HOME/venvs/sam2/bin/pip" install --no-build-isolation --no-deps -e . || \
  SAM2_BUILD_CUDA=0 "$BASE_HOME/venvs/sam2/bin/pip" install --no-deps .

if [ ! -s "$BASE_HOME/models/sam2.1_hiera_large.pt" ]; then
  curl -sSL -m 1200 https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_large.pt \
    -o "$BASE_HOME/models/sam2.1_hiera_large.pt"
fi
"$BASE_HOME/venvs/sam2/bin/python" -c "import torch, sam2; print('SAM2 ready:', torch.__version__, torch.cuda.is_available())"
