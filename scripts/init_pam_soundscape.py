# SPDX-License-Identifier: AGPL-3.0-only
"""
Create the soundscape tables in pam_db (app/pam/migrations/0013_soundscape.sql).

    venv/Scripts/python -m scripts.init_pam_soundscape            # dry run: shows what exists
    venv/bin/python -m scripts.init_pam_soundscape --apply        # create (idempotent)

Run BEFORE deploying the soundscape page code. Data are loaded by the separate `soundscape`
repository (`python -m soundscape.cli load`), not by biomon.
"""
import argparse
import os
import re

from app import create_app
from app.pam.utils import get_pam_engine

_SQL = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations', '0013_soundscape.sql')
TABLES = ('soundscape_feature_sets', 'soundscape_indices', 'soundscape_days',
          'soundscape_values', 'soundscape_aggregates')


def _existing(conn):
    rows = conn.exec_driver_sql(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
        "AND table_name LIKE 'soundscape_%%'").fetchall()
    return {r[0] for r in rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    app = create_app()
    with app.app_context():
        engine = get_pam_engine()
        print(f"pam_db: {engine.url}")
        with engine.connect() as conn:
            have = _existing(conn)
        for t in TABLES:
            print(f"  {t}: {'exists' if t in have else 'missing'}")
        if not args.apply:
            print("Dry run. Re-run with --apply to create the missing tables.")
            return
        with open(os.path.abspath(_SQL), 'r', encoding='utf-8') as f:
            sql = f.read()
        main_part, _, tail = sql.partition('COMMIT;')
        body = re.sub(r'(?im)^\s*BEGIN\s*;\s*$', '', main_part)
        with engine.begin() as conn:
            conn.exec_driver_sql(body)
        with engine.begin() as conn:
            conn.exec_driver_sql(tail)
        with engine.connect() as conn:
            have = _existing(conn)
            comp = conn.exec_driver_sql(
                "SELECT attcompression FROM pg_attribute WHERE attrelid = 'soundscape_values'::regclass "
                "AND attname = 'v'").scalar()
        print("Created." if all(t in have for t in TABLES) else "Some tables are still missing!")
        print(f"  soundscape_values.v compression: {comp or 'default'}")


if __name__ == '__main__':
    main()
