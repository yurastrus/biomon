# SPDX-License-Identifier: AGPL-3.0-only
"""
Migration 0023 in pam_db: random selection of segments with adaptive thresholds.

    venv/bin/python -m scripts.init_pam_segment_rates            # dry run
    venv/bin/python -m scripts.init_pam_segment_rates --apply

Idempotent. Stop the audio worker, apply, then deploy the code (app/pam/segment_rates.py).
"""
import argparse
import os

from sqlalchemy import text

from app import create_app
from app.pam.utils import get_pam_engine

SQL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'pam', 'migrations',
                   '0023_segment_rates.sql')


def report(conn):
    done = conn.execute(text("SELECT count(*) FROM information_schema.columns WHERE table_name = 'segments' "
                             "AND column_name = 'selection_probability'")).scalar()
    print(f"  migration 0023: {'applied' if done else 'not applied'}")
    print('  species by audio_verify_percent (None = automatic):', [tuple(r) for r in conn.execute(text(
        'SELECT audio_verify_percent, count(*) FROM species GROUP BY 1 ORDER BY 2 DESC'))])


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
        if not args.apply:
            print('Dry run. Re-run with --apply.')
            return
        with open(SQL, encoding='utf-8') as f:
            sql = f.read().split('BEGIN;', 1)[1].rsplit('COMMIT;', 1)[0]
        with engine.begin() as conn:
            conn.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
            conn.exec_driver_sql(sql)
        with engine.connect() as conn:
            report(conn)
        print('Done.')


if __name__ == '__main__':
    main()
