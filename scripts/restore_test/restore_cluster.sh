#!/bin/bash
# Full restore of the nightly dumps into the LOCAL cluster inside WSL (never run on the server).
#   wsl -d Ubuntu-24.04 -u root -- bash restore_cluster.sh <dir with *.sql.gz> [db ...]
# Order: roles, then every database in parallel. Databases that already exist are left alone;
# pass --recreate to drop and load them again. Logs: /var/log/restore_test/<db>.log
set -uo pipefail
grep -qi microsoft /proc/version || { echo "not WSL, refusing"; exit 2; }
RECREATE=0; [ "${1:-}" = "--recreate" ] && { RECREATE=1; shift; }
DIR="$1"; shift
LOG=/var/log/restore_test; mkdir -p "$LOG"; chown postgres "$LOG"
PG="${PG:-sudo -u postgres}"   # another cluster: PG="sudo -u postgres env PGPORT=5445"
# Dumps since 2027-01-01 (pg_dump --create) make their database themselves. Older ones store neither the owner nor the settings of a database,
# so for those they are written down here (taken from the server on 2027-01-01).
declare -A OWNER=([biomon_project_db]=biomon_user [ct_db]=ct_user [pam_db]=pam_user [sdm_db]=sdm_user
  [myproject_db]=myproject_user [cbm_db]=cbm_user [wuos_db]=wuos_user [geodata]=geodata_editors
  [geoserver_gwc_stats]=geoserver_user)
DBS=("$@"); [ ${#DBS[@]} -gt 0 ] || DBS=("${!OWNER[@]}")

zcat "$DIR"/globals_roles_*.sql.gz | $PG psql -X -q -d postgres > "$LOG/globals.log" 2>&1
grep ERROR "$LOG/globals.log" | grep -v 'already exists' && echo "^ roles: unexpected errors"

with_create() { [ "$(zcat "$1" 2>/dev/null | head -80 | grep -a -c '^CREATE DATABASE ')" != 0 ]; }
restore_one() {
  local db=$1 f t0=$SECONDS rc
  f=$(ls "$DIR/${db}"_backup_*.sql.gz | tail -1) || return 1
  if [ "$($PG psql -XAtc "select 1 from pg_database where datname='$db'")" = 1 ]; then
    [ $RECREATE = 1 ] || { echo "$db: exists, skipped"; return 0; }
    $PG dropdb --force "$db"
  fi
  if with_create "$f"; then
    zcat "$f" | $PG psql -X -q -v ON_ERROR_STOP=1 -d postgres > "$LOG/$db.log" 2>&1
    rc=$?
    echo "$db: exit $rc, $((SECONDS-t0)) s, errors $(grep -c ERROR "$LOG/$db.log") (--create)"
    return $rc
  fi
  $PG createdb -T template0 -E UTF8 --locale=en_US.UTF-8 -O "${OWNER[$db]}" "$db" || return 1
  zcat "$f" | $PG psql -X -q -v ON_ERROR_STOP=1 -d "$db" > "$LOG/$db.log" 2>&1
  rc=$?
  echo "$db: exit $rc, $((SECONDS-t0)) s, errors $(grep -c ERROR "$LOG/$db.log")"
  return $rc
}
for db in "${DBS[@]}"; do restore_one "$db" & done
wait
has() { [[ " ${DBS[*]} " == *" $1 "* ]] && ! with_create "$(ls "$DIR/$1"_backup_*.sql.gz | tail -1)"; }
# settings of single databases are not in the older dumps either
if has pam_db; then
  $PG psql -Xqc "alter database pam_db set idle_in_transaction_session_timeout='5min'" \
    -c "alter database pam_db set idle_session_timeout='5min'"
fi
if has geodata; then $PG psql -Xqc "alter database geodata set search_path=\"\$user\", public, sde"; fi
