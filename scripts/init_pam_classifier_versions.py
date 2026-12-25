# SPDX-License-Identifier: AGPL-3.0-only
"""
Migration 0022 in pam_db: classifier versions behind the scores, score history, recordings
unique by name without extension, species seasons and the frog species.

    venv/bin/python -m scripts.init_pam_classifier_versions            # dry run, with counts
    venv/bin/python -m scripts.init_pam_classifier_versions --apply

Idempotent. Run BEFORE deploying the code (app/pam/classifier_versions.py).
"""
import argparse
import os
import time

from sqlalchemy import text

from app import create_app
from app.pam.utils import get_pam_engine

SQL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'pam', 'migrations',
                   '0022_classifier_versions.sql')
FROGS = ['Bombina bombina', 'Bombina variegata', 'Bufo bufo', 'Bufotes viridis', 'Hyla orientalis',
         'Pelobates fuscus', 'Pelophylax lessonae', 'Pelophylax ridibundus', 'Rana arvalis',
         'Rana dalmatina', 'Rana temporaria']
CHECKS = (
    ('recordings', 'SELECT count(*) FROM recordings'),
    ('  of them classified by the server', "SELECT count(DISTINCT recording_id) FROM audio_uploads WHERE status = 'done'"),
    ('detections (estimate)', "SELECT reltuples::bigint FROM pg_class WHERE oid = 'detections'::regclass"),
    ('  of them from the server', "SELECT count(*) FROM detections WHERE recording_id IN "
                                  "(SELECT recording_id FROM audio_uploads WHERE status = 'done')"),
    ('file names equal but for the extension (must be 0)',
     r"SELECT count(*) FROM (SELECT 1 FROM recordings GROUP BY regexp_replace(filename, '\.[A-Za-z0-9]+$', '') "
     r"HAVING count(*) > 1) x"),
    ('uploads waiting', "SELECT count(*) FROM audio_uploads WHERE status IN ('queued', 'running')"),
)


def applied(conn):
    return conn.execute(text("SELECT to_regclass('detection_score_history')")).scalar() is not None


def report(conn):
    for label, sql in CHECKS:
        print(f'  {label}: {conn.execute(text(sql)).scalar()}')
    print('  frog species in the table:', [tuple(r) for r in conn.execute(text(
        'SELECT species_id, scientific_name, audio_min_confidence, required_role FROM species '
        'WHERE scientific_name = ANY(:n) ORDER BY 2'), {'n': FROGS})])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    app = create_app()
    with app.app_context():
        engine = get_pam_engine()
        print(f'pam_db: {engine.url}')
        with engine.connect() as conn:
            report(conn)
            print(f"  migration 0022: {'applied' if applied(conn) else 'not applied'}")
        if not args.apply:
            print('Dry run. Re-run with --apply.')
            return
        with open(SQL, encoding='utf-8') as f:
            parts = [p.split('COMMIT;')[0] for p in f.read().split('BEGIN;')[1:]]
        for part in parts:                      # tables first, then the long labelling without a table lock
            started = time.monotonic()
            with engine.begin() as conn:
                conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
                conn.exec_driver_sql(part)
            print(f'  part done in {time.monotonic() - started:.1f} s')
        with engine.connect() as conn:
            for t in ('recordings', 'segments'):
                print(f'  {t} by classifier:', dict(conn.execute(text(
                    f'SELECT classifier_id, count(*) FROM {t} GROUP BY 1')).fetchall()))
        print('Done.')


if __name__ == '__main__':
    main()
