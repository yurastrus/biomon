# SPDX-License-Identifier: AGPL-3.0-only
"""
Migration 0020 in pam_db (app/pam/migrations/0020_audio_ingest.sql): the audio
upload queue and the table for sampled below-threshold detections.

    venv/bin/python -m scripts.init_pam_audio_ingest            # dry run
    venv/bin/python -m scripts.init_pam_audio_ingest --apply

Idempotent. Run BEFORE deploying the code that uses the tables.
"""
import argparse
import os

from sqlalchemy import text

from app import create_app
from app.pam.utils import get_pam_engine

_SQL = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                    '0020_audio_ingest.sql')
TABLES = ('audio_uploads', 'audio_below_threshold_detections')


def missing(conn):
    return [t for t in TABLES
            if conn.execute(text('SELECT to_regclass(:t)'), {'t': t}).scalar() is None]


def apply(engine):
    with open(os.path.abspath(_SQL), 'r', encoding='utf-8') as f:
        body = f.read().replace('BEGIN;', '').replace('COMMIT;', '')
    with engine.begin() as conn:
        conn.exec_driver_sql(body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    app = create_app()
    with app.app_context():
        engine = get_pam_engine()
        print(f'pam_db: {engine.url}')
        with engine.connect() as conn:
            print(f'  missing tables: {missing(conn) or "none"}')
        if not args.apply:
            print('Dry run. Re-run with --apply.')
            return
        apply(engine)
        with engine.connect() as conn:
            print(f'Done. Missing now: {missing(conn) or "none"}')


if __name__ == '__main__':
    main()
