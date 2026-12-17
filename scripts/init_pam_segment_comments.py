# SPDX-License-Identifier: AGPL-3.0-only
"""
Create the verifier comments table in pam_db (app/pam/migrations/0018_segment_comments.sql).

    venv/Scripts/python -m scripts.init_pam_segment_comments            # dry run
    venv/bin/python -m scripts.init_pam_segment_comments --apply        # create (idempotent)

Order does not matter: without the table the verification page hides the comment field
and answers are saved as before.
"""
import argparse
import os

from app import create_app
from app.pam.utils import get_pam_engine

_SQL = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations', '0018_segment_comments.sql')


def _state(conn):
    if not conn.exec_driver_sql("SELECT to_regclass('public.pam_segment_comments') IS NOT NULL").scalar():
        return None
    return conn.exec_driver_sql("SELECT count(*) FROM pam_segment_comments").scalar()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    app = create_app()
    with app.app_context():
        engine = get_pam_engine()
        print(f"pam_db: {engine.url}")
        with engine.connect() as conn:
            n = _state(conn)
        print(f"  pam_segment_comments: {'missing' if n is None else f'exists, {n} comments'}")
        if not args.apply:
            print("Dry run. Re-run with --apply to create the table.")
            return
        with open(os.path.abspath(_SQL), 'r', encoding='utf-8') as f:
            body = f.read().replace('BEGIN;', '').replace('COMMIT;', '')
        with engine.begin() as conn:
            conn.exec_driver_sql(body)
        with engine.connect() as conn:
            print(f"Done: pam_segment_comments has {_state(conn)} comments.")


if __name__ == '__main__':
    main()
