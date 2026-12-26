# SPDX-License-Identifier: AGPL-3.0-only
"""
Migration 0024 in pam_db: position of the verified 3 s window inside a clip.

    venv/bin/python -m scripts.init_pam_segment_window            # dry run
    venv/bin/python -m scripts.init_pam_segment_window --apply

Idempotent. Apply before the code: the verification page reads the column.
"""
import argparse
import os

from sqlalchemy import text

from app import create_app
from app.pam.utils import get_pam_engine

SQL = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'pam', 'migrations',
                   '0024_segment_window.sql')


def report(conn):
    done = conn.execute(text("SELECT count(*) FROM information_schema.columns WHERE table_name = 'segments' "
                             "AND column_name = 'window_start_s'")).scalar()
    print(f"  migration 0024: {'applied' if done else 'not applied'}")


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
