# SPDX-License-Identifier: AGPL-3.0-only
"""
Migrations 0020 and 0021 in pam_db (app/pam/migrations): the audio upload queue, the
table for sampled below-threshold detections, and the "no copy needed" mark.

    venv/bin/python -m scripts.init_pam_audio_ingest            # dry run
    venv/bin/python -m scripts.init_pam_audio_ingest --apply

Idempotent. Run BEFORE deploying the code that uses the tables.
"""
import argparse
import os

from sqlalchemy import text

from app import create_app
from app.pam.utils import get_pam_engine

_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'pam', 'migrations')
MIGRATIONS = ('0020_audio_ingest.sql', '0021_audio_no_copy.sql')
TABLES = ('audio_uploads', 'audio_below_threshold_detections')


def missing(conn):
    out = [t for t in TABLES
           if conn.execute(text('SELECT to_regclass(:t)'), {'t': t}).scalar() is None]
    if conn.execute(text("""SELECT 1 FROM information_schema.columns
                            WHERE table_name = 'audio_uploads' AND column_name = 'no_copy'""")).scalar() is None:
        out.append('audio_uploads.no_copy')
    return out


def apply(engine):
    with engine.begin() as conn:
        conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        for name in MIGRATIONS:
            with open(os.path.join(_FOLDER, name), 'r', encoding='utf-8') as f:
                conn.exec_driver_sql(f.read().replace('BEGIN;', '').replace('COMMIT;', ''))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    app = create_app()
    with app.app_context():
        engine = get_pam_engine()
        print(f'pam_db: {engine.url}')
        with engine.connect() as conn:
            print(f'  missing: {missing(conn) or "none"}')
        if not args.apply:
            print('Dry run. Re-run with --apply.')
            return
        apply(engine)
        with engine.connect() as conn:
            print(f'Done. Missing now: {missing(conn) or "none"}')


if __name__ == '__main__':
    main()
