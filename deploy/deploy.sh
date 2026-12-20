#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
test -f .env || { echo 'Missing server .env'; exit 1; }
chmod 600 .env
# Read only simple deployment variables. Never execute the env file as shell.
for name in TORCH_VERSION VISION_VERSION TORCH_BACKEND GPU_DEVICES PUBLIC_ACCESS_MODE; do
  value=$(sed -n "s/^${name}=//p" .env | tail -1 | tr -d '\r')
  [[ -z "$value" ]] || export "$name=$value"
done
[[ "${TORCH_BACKEND:-cu126}" =~ ^cu[0-9]+$ ]] || { echo 'Production requires a CUDA wheel family'; exit 1; }
export DOCKER_GID=$(stat -c %g /var/run/docker.sock)
compose=(docker compose --env-file .env -f deploy/docker-compose.prod.yml --profile "${PUBLIC_ACCESS_MODE:-tunnel}")
if grep -q '^SDK_ENABLED=1$' .env; then
  compose+=(-f deploy/docker-compose.sdk.yml)
fi
export EVAL_IMAGE="cynaptics/eval-base:${TORCH_BACKEND:-cu126}-${TORCH_VERSION:-2.8.0}"
case "${1:-}" in
  --start) exec "${compose[@]}" start ;;
  --stop) exec "${compose[@]}" stop ;;
  --check|"") ;;
  *) echo 'Unknown deployment option'; exit 1 ;;
esac
"${compose[@]}" config --format json | python3 -B deploy/preflight.py
if [[ "${1:-}" == --check ]]; then exit 0; fi
test -s /srv/cynaptics/data/app.db || echo "First deployment or empty database. Check the owner and seed emails."
EVAL_IMAGE= bash deploy/server-check.sh
for dir in data scratch; do sudo install -d -o 10002 -g 11000 -m 2770 "/srv/cynaptics/$dir"; done
for dir in quarantine backups; do sudo install -d -o 10002 -g 11000 -m 0700 "/srv/cynaptics/$dir"; done
for dir in reports predictions; do sudo install -d -o 10004 -g 11000 -m 0700 "/srv/cynaptics/$dir"; done
sudo install -d -o 10003 -g 11000 -m 0700 /srv/cynaptics/venvs
sudo install -d -m 0755 /srv/cynaptics/wheels /opt/cynaptics
bash deploy/build-evaluation.sh
"${compose[@]}" build
"${compose[@]}" run --rm --no-deps evaluator python -c '
import os
from pathlib import Path
from app.config import settings
from app.evaluator.metrics import read_labels
read_labels(Path(os.environ["GROUND_TRUTH"]), "label", settings.classes)
'
"${compose[@]}" run --rm --no-deps api python -c '
from app.config import settings
from app.maintenance import backup
from pathlib import Path
import time
db = Path(settings.database_path)
if db.exists():
    if not db.stat().st_size:
        raise SystemExit("Unexpected empty production database")
    backup(db, db.parent.parent / "backups", int(time.time()))
    print("Verified pre-migration SQLite backup")
'
sudo install -m 0444 starter_kit/local_harness.py /opt/cynaptics/harness.py
"${compose[@]}" up -d --no-build --remove-orphans --wait --wait-timeout 180
