#!/bin/bash
# Write fingerprint and row sums of the local databases: local_cmp.sh <out dir> <db> ...
OUT="$1"; shift; cd "$(dirname "$0")"
for d in "$@"; do for k in fingerprint rowsums; do
  sudo -u postgres psql -X -d "$d" < $k.sql > "$OUT/$d.$k.local" 2>&1 & done; done; wait
