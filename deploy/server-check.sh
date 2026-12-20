#!/usr/bin/env bash
set -euo pipefail
docker info >/dev/null
docker compose version
command -v nvidia-smi >/dev/null
command -v nvidia-container-cli >/dev/null
nvidia-smi --query-gpu=index,name,driver_version,memory.total --format=csv
df -h /srv
if [[ -n "${EVAL_IMAGE:-}" ]]; then
  IFS=, read -ra devices <<< "${GPU_DEVICES:-0}"
  for gpu in "${devices[@]}"; do
    [[ "$gpu" =~ ^[0-9]+$ ]]
    docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
      --tmpfs /tmp --gpus "device=$gpu" "$EVAL_IMAGE" python /opt/verify.py cuda
  done
fi
