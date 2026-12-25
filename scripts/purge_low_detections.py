# SPDX-License-Identifier: AGPL-3.0-only
"""
Remove PAM detections with a score below the threshold of their species
(species.audio_min_confidence; owner's decision, 2026-12-25) to free disk space.

    python -m scripts.purge_low_detections count
    python -m scripts.purge_low_detections dump    /big/disk/file.csv.gz   # copy of what will go
    python -m scripts.purge_low_detections delete  /big/disk/file.csv.gz   # only with a complete copy
    python -m scripts.purge_low_detections rebuild                         # give the space back

Kept: every detection linked to a segment, a verification or bat details, and rows added after `dump`.
Four birds whose low scores are proven reliable have the threshold 0.1 in the table. WARNING: four frogs
(Pelophylax ridibundus, Rana temporaria, Rana arvalis, Hyla orientalis) were kept in 2026-12 but have 0.5
in the table: a new run would delete their old low rows too.
The first run (2026-12-25) used 0.25 for all but those eight; the second one the species thresholds.

    python -m scripts.purge_low_detections restore /big/disk/file.csv.gz ["Bubo bubo"]   # all or one species
    python -m scripts.purge_low_detections test-restore /big/disk/file.csv.gz   # same, rolled back, first rows only
"""
import gzip
import io
import itertools
import json
import shutil
import sys
import time

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import create_app
from app.pam.utils import get_pam_engine

LINKED = ('segments', 'detection_verification_map', 'bat_detection_details', 'detection_score_history')
STEP = 400_000                   # detection ids per transaction
MIN_FREE = 1.2e9                 # stop when the database disk has less


def condition(conn):
    """The thresholds are read once and written into the SQL, so dump and delete compare the same way."""
    groups = {}
    for i, t in conn.execute(text('SELECT species_id, audio_min_confidence FROM species ORDER BY 1')).fetchall():
        groups.setdefault(float(t), []).append(str(int(i)))
    low = ' OR '.join(f"(d.confidence < {t} AND d.species_id IN ({','.join(ids)}))" for t, ids in sorted(groups.items()))
    links = ' '.join(f'AND NOT EXISTS (SELECT 1 FROM {t} x WHERE x.detection_id = d.detection_id)' for t in LINKED)
    return f'({low}) AND d.conf_perch_v2 IS NULL {links}'


def free():
    return shutil.disk_usage('/').free


def count(engine):
    with engine.connect() as c:
        print('to delete:', c.execute(text(f'SELECT count(*) FROM detections d WHERE {condition(c)}')).scalar())
        for t in LINKED:
            idx = c.execute(text("SELECT indexdef FROM pg_indexes WHERE tablename = :t "
                                 "AND indexdef ~ '\\(detection_id[,)]'"), {'t': t}).scalars().all()
            print(f'  {t}: index on detection_id: {bool(idx)}')
        print('  free on /:', round(free() / 1e9, 2), 'GB')


def dump(engine, path):
    with engine.connect() as c:
        top = c.execute(text('SELECT max(detection_id) FROM detections')).scalar()
        sql = f'SELECT d.* FROM detections d WHERE d.detection_id <= {top} AND {condition(c)}'
        cur = c.connection.cursor()
        with gzip.open(path, 'wb', compresslevel=3) as f:
            cur.copy_expert(f'COPY ({sql}) TO STDOUT CSV HEADER', f)
        rows = cur.rowcount
    with gzip.open(path, 'rb') as f:                  # read the whole copy back
        lines = sum(block.count(b'\n') for block in iter(lambda: f.read(1 << 22), b'')) - 1
    print('exported', rows, 'read back', lines)
    if rows != lines:
        sys.exit('the copy is not complete')
    with open(path + '.json', 'w') as f:
        json.dump({'rows': rows, 'max_detection_id': top}, f)


def delete(engine, path):
    with open(path + '.json') as f:
        info = json.load(f)
    total, started = 0, time.monotonic()
    with engine.connect() as c:
        where = condition(c)
        c.commit()
        for lo in range(0, info['max_detection_id'] + 1, STEP):
            if free() < MIN_FREE:
                sys.exit(f'stopped at id {lo}: too little disk space; {total} deleted. Run again to go on.')
            hi = min(lo + STEP - 1, info['max_detection_id'])
            total += c.execute(text(f'DELETE FROM detections d WHERE d.detection_id BETWEEN {lo} AND {hi} '
                                    f'AND {where}')).rowcount
            c.commit()
            if lo // STEP % 10 == 0:
                print(f'id {hi}: {total} deleted, {time.monotonic() - started:.0f} s, '
                      f'free {free() / 1e9:.2f} GB', flush=True)
            time.sleep(0.2)
    print('DELETED', total, 'of', info['rows'], 'in the copy')
    if total > info['rows']:
        sys.exit('MORE rows deleted than saved')


def restore(engine, path, species=None, limit=None):
    """Put the saved rows back in blocks; rows that exist again or have lost their recording are skipped."""
    read = back = 0
    with engine.connect() as c:
        sid = None
        if species:
            sid = c.execute(text('SELECT species_id FROM species WHERE scientific_name = :n'), {'n': species}).scalar()
            if sid is None:
                sys.exit(f'no such species: {species}')
        with gzip.open(path, 'rt', encoding='utf-8', newline='') as f:
            header = f.readline().strip()
            at = header.split(',').index('species_id')
            while True:
                block = list(itertools.islice(f, limit or 500_000))
                if not block:
                    break
                read += len(block)
                if sid is not None:
                    block = [x for x in block if x.split(',')[at] == str(sid)]
                if block:
                    c.exec_driver_sql('CREATE TEMP TABLE back (LIKE detections) ON COMMIT DROP')
                    c.connection.cursor().copy_expert(f'COPY back ({header}) FROM STDIN CSV', io.StringIO(''.join(block)))
                    if limit:            # before the purge the rows are still there: take them out first
                        c.exec_driver_sql('DELETE FROM detections d USING back b WHERE d.detection_id = b.detection_id')
                    back += c.exec_driver_sql(
                        f'INSERT INTO detections ({header}) SELECT {header} FROM back b WHERE EXISTS '
                        '(SELECT 1 FROM recordings r WHERE r.recording_id = b.recording_id) '
                        'ON CONFLICT DO NOTHING').rowcount
                if limit:
                    c.rollback()
                    print(f'TEST, rolled back: {len(block)} rows read, {back} would be restored')
                    return
                c.commit()
                print(f'{read} read, {back} restored, free {free() / 1e9:.2f} GB', flush=True)
                if free() < MIN_FREE:
                    sys.exit('stopped: too little disk space. Run again after freeing some.')
    print('RESTORED', back)


def test_restore(engine, path):
    restore(engine, path, limit=20_000)


def rebuild(engine):
    with engine.connect().execution_options(isolation_level='AUTOCOMMIT') as c:
        def step(sql):
            t = time.monotonic()
            c.exec_driver_sql(sql)
            print(f'{sql}: {time.monotonic() - t:.0f} s, free {free() / 1e9:.2f} GB', flush=True)
        step('VACUUM (ANALYZE) detections')
        for (name,) in c.execute(text("SELECT indexrelid::regclass::text FROM pg_index WHERE indrelid = "
                                      "'detections'::regclass ORDER BY pg_relation_size(indexrelid)")).fetchall():
            step(f'REINDEX INDEX CONCURRENTLY {name}')
        # A full rewrite needs room for the live rows (under 75 bytes each) and for the fresh indexes.
        need = c.execute(text("SELECT pg_indexes_size('detections') + 75 * reltuples::bigint FROM pg_class "
                              "WHERE oid = 'detections'::regclass")).scalar()
        if free() < need + 1e9:
            sys.exit(f'not enough space for VACUUM FULL: needs {need / 1e9:.1f} GB and 1 GB spare')
        c.exec_driver_sql("SET lock_timeout = '10s'")
        for attempt in range(30):         # a dump or a long report may hold the table
            try:
                return step('VACUUM (FULL, ANALYZE) detections')
            except OperationalError as e:
                print('table is busy, trying again in a minute:', str(e.orig).strip()[:80], flush=True)
                time.sleep(60)
        sys.exit('VACUUM FULL did not get the table')


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('count', 'dump', 'delete', 'restore', 'test-restore', 'rebuild'):
        sys.exit(__doc__)
    with create_app().app_context():
        globals()[sys.argv[1].replace('-', '_')](get_pam_engine(), *sys.argv[2:])


if __name__ == '__main__':
    main()
