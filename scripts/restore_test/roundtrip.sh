#!/bin/bash
# Dump each restored database again and compare it with the original backup.
#   wsl -d Ubuntu-24.04 -u root -- bash roundtrip.sh <dir with *.sql.gz> <db> ...
# IDENTICAL  byte for byte (only the random \restrict token of each pg_dump run is removed)
# SAME ROWS  the same lines in every table, but rows lie in another physical order, and/or
#            PostgreSQL prints a CHECK or partial index (x IN (...)) with the casts in another place after a reload
# DIFFERENT  something else; the differing lines are in /tmp/rt_<db>.diff
DIR="$1"; shift
export LC_ALL=C
norm() { grep -a -v -E '^\\(un)?restrict '; }
# prefix data rows with their table, flatten casts in CHECK lines, then sort
canon() {
  awk '/^COPY .* FROM stdin;$/ {t=$2; print; next} t!="" && $0=="\\." {t=""; print; next}
       t!="" {print t "\t" $0; next}
       /CONSTRAINT .* CHECK|^CREATE INDEX .* WHERE/ {gsub(/::character varying|::text|\[\]|[()]/,"")} {print}' | sort -S 1G --parallel=4
}
one() {
  local db=$1 f; f=$(ls "$DIR/${db}"_backup_*.sql.gz | tail -1)
  local c=(); [ "$(zcat "$f" | head -80 | grep -a -c '^CREATE DATABASE ')" != 0 ] && c=(--create)
  if cmp -s <(zcat "$f" | norm) <(${PG:-sudo -u postgres} pg_dump "${c[@]}" "$db" | norm); then echo "IDENTICAL $db"; return; fi
  diff -a <(zcat "$f" | norm | canon) <(${PG:-sudo -u postgres} pg_dump "${c[@]}" "$db" | norm | canon) > "/tmp/rt_$db.diff"
  [ -s "/tmp/rt_$db.diff" ] && echo "DIFFERENT $db ($(wc -l < "/tmp/rt_$db.diff") lines)" || echo "SAME ROWS $db"
}
for db in "$@"; do one "$db" & done; wait
