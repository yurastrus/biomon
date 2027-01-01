#!/bin/bash
# Copy the newest nightly dumps from the server (read only there) and check their sha256. Git Bash.
#   bash scripts/restore_test/get_dumps.sh [target dir, default ~/pg_restore_test/dumps]
set -euo pipefail
OUT="${1:-$HOME/pg_restore_test/dumps}"; mkdir -p "$OUT"; cd "$OUT"
S="ssh -o BatchMode=yes -o ClearAllForwardings=yes yurastrus.dev"; SRC=/home/yura/backups/postgres
STAMP=$($S "ls -t $SRC/globals_roles_*.sql.gz | head -1" | sed -E 's/.*globals_roles_(.*)\.sql\.gz/\1/')
$S "cd $SRC && sha256sum *_$STAMP.sql.gz" > SHA256SUMS.new
pids=(); while read -r _ f; do f=${f#\*}; [ -f "$f" ] || { scp -q -o ClearAllForwardings=yes "yurastrus.dev:$SRC/$f" . & pids+=($!); }; done < SHA256SUMS.new
for p in "${pids[@]}"; do wait "$p"; done
mv SHA256SUMS.new SHA256SUMS; sha256sum -c SHA256SUMS
echo "older dumps in $OUT are not deleted; the restore takes the newest file of each database"
