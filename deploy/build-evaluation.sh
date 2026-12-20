#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${TORCH_VERSION:=2.8.0}" "${VISION_VERSION:=0.23.0}" "${TORCH_BACKEND:=cu126}"
args=(--build-arg "TORCH_VERSION=$TORCH_VERSION" --build-arg "VISION_VERSION=$VISION_VERSION")
docker build "${args[@]}" --build-arg TORCH_BACKEND=cpu --target fingerprint -t cynaptics/fingerprint:cpu eval-images
docker build "${args[@]}" --build-arg TORCH_BACKEND=cpu --target evaluation -t cynaptics/eval-base:cpu eval-images
if [[ "$TORCH_BACKEND" != cpu ]]; then
  image="cynaptics/eval-base:$TORCH_BACKEND-$TORCH_VERSION"
  docker build "${args[@]}" --build-arg "TORCH_BACKEND=$TORCH_BACKEND" --target evaluation -t "$image" eval-images
  EVAL_IMAGE="$image" bash deploy/server-check.sh
fi
