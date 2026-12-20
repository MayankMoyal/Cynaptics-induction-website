#!/usr/bin/env bash
set -euo pipefail
: "${BACKUP_TARGET:?Set the private rsync target first}"
rsync -a --include='snapshot-*.db' --exclude='*' -- /srv/cynaptics/backups/ "$BACKUP_TARGET/"
