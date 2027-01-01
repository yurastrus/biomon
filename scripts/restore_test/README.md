# Restore test and local copy of the databases

Proves that the nightly dumps can rebuild every database, and leaves a full local copy for
experiments and development. Nothing here writes to the server.

Step-by-step guide for a real emergency (Ukrainian): [RESTORE.uk.md](RESTORE.uk.md).

The copy lives in WSL (`Ubuntu-24.04`), PostgreSQL 16 + PostGIS from the Ubuntu packages, the same
versions as on the server; cluster `restore`, named `biomon-local-restore`, port 5432 (localhost only).
Port 5432 is deliberate: the foreign tables of pam_db, myproject_db and cbm_db point to 127.0.0.1:5432.
**Port 5433 on this machine is the tunnel to PRODUCTION.**

## Use the copy

```powershell
venv\Scripts\python scripts\local_db.py                            # site, http://localhost:5002
venv\Scripts\python scripts\local_db.py scripts.some_module        # run a script against the copy
venv\Scripts\python scripts\local_db.py flask db upgrade           # try a migration
```

The launcher refuses to start if any address is not the local cluster, and switches e-mail and messengers off.
Photos and audio are not part of the copy. Logins are the real ones: the copy holds personal data, do not share it.

## Refresh the copy or repeat the test (about 10 min, mostly download)

```bash
export MSYS_NO_PATHCONV=1
bash scripts/restore_test/get_dumps.sh
R=/mnt/c/Users/IuriiStrus/repositories/biomon/scripts/restore_test; D=/mnt/c/Users/IuriiStrus/pg_restore_test/dumps
ALL="biomon_project_db ct_db pam_db sdm_db geodata myproject_db cbm_db wuos_db geoserver_gwc_stats"
wsl -d Ubuntu-24.04 -u root -- bash $R/restore_cluster.sh --recreate $D $ALL    # ERASES local changes
wsl -d Ubuntu-24.04 -u root -- bash $R/roundtrip.sh $D $ALL                     # restored = backup?
venv/Scripts/python scripts/local_db.py scripts.restore_test.smoke_app          # does the site work?
```

Against the live server: run `fingerprint.sql` (schema, triggers, functions, keys, rights) and `rowsums.sql`
(row count and content hash per table, read only) on both sides and diff; `local_cmp.sh` writes the local side.

## Result of 2027-01-01 (dumps of 02:30 UTC)

- All 9 databases and the roles restored with 0 errors; slowest: geodata 3 min, pam_db 39 s, ct_db 14 s.
- Dumped again: 4 databases byte-identical, 4 identical after sorting rows, geodata differs in one printed CHECK
  (`- 0.00027` against `'-0.00027'::numeric`, same value).
- Against live: no object missing; table contents equal except ct_db rows changed after the dump
  (votes up to the last id of the dump have the same hash).
- Google Drive holds the same 20 files (`rclone check`).

## Real restore: what the dumps do NOT contain

Dumps made after 2027-01-01 use `pg_dump --create` and carry the first three rows of this table themselves.
**They also switch to their own database by name: `psql -d scratch < dump` would write into the live one.**
Restore them only with the commands of `server-ops/docs/RUNBOOK.md`, "Restoring", or with `restore_cluster.sh`.
In older dumps these must be set by hand (`restore_cluster.sh` recognises both kinds):

| Lost | Value |
|---|---|
| owner of each database | the `OWNER` list in `restore_cluster.sh`; without it the app user cannot create tables |
| pam_db settings | `idle_in_transaction_session_timeout` and `idle_session_timeout` = 5min |
| geodata settings | `search_path = "$user", public, sde` |
| CONNECT for `geodata_readers`, `gwc_user` | harmless, PUBLIC has it |

`backup-run` also has no step for `postgresql.conf`, the `.env` files, nginx, photos and audio.
Only two nights of dumps are kept, on the server and on Drive alike.
To restore one database into a cluster that still has it, load into a new empty database, check it, then rename.
