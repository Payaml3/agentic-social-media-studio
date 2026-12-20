#!/usr/bin/env bash
# Runs inside the rented GPU pod (channelkit/runpod_worker.py starts it from /work).
set -euo pipefail
echo "STEP install"
# torch built for CUDA 12.6 runs on every RunPod host (some still have 12.x drivers; PyPI's default needs 13)
pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cu126  # torchvision: the inspector's image processor
pip install -q -r genvideo/requirements.txt
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
echo "STEP generate"
python genvideo/gen.py jobs out
