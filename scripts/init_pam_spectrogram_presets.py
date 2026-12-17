# SPDX-License-Identifier: AGPL-3.0-only
"""
Create the spectrogram band presets table in pam_db (app/pam/migrations/0015_spectrogram_presets.sql).

    venv/Scripts/python -m scripts.init_pam_spectrogram_presets            # dry run: shows what exists
    venv/bin/python -m scripts.init_pam_spectrogram_presets --apply        # create + seed (idempotent)

Order does not matter: without the table the verification page works and offers no
presets. Seed rows are added only while the table is empty.
"""
import argparse
import os

from app import create_app
from app.pam.utils import get_pam_engine

_SQL = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                    '0015_spectrogram_presets.sql')


def _state(conn):
    exists = conn.exec_driver_sql(
        "SELECT to_regclass('public.pam_spectrogram_presets') IS NOT NULL").scalar()
    if not exists:
        return False, []
    rows = conn.exec_driver_sql(
        "SELECT name_uk, bands::text FROM pam_spectrogram_presets ORDER BY sort_order, id").fetchall()
    return True, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    app = create_app()
    with app.app_context():
        engine = get_pam_engine()
        print(f"pam_db: {engine.url}")
        with engine.connect() as conn:
            exists, rows = _state(conn)
        print(f"  pam_spectrogram_presets: {'exists, ' + str(len(rows)) + ' presets' if exists else 'missing'}")
        if not args.apply:
            print("Dry run. Re-run with --apply to create the table and seed the presets.")
            return
        with open(os.path.abspath(_SQL), 'r', encoding='utf-8') as f:
            sql = f.read()
        body = sql.replace('BEGIN;', '').replace('COMMIT;', '')
        with engine.begin() as conn:
            conn.exec_driver_sql(body)
        with engine.connect() as conn:
            exists, rows = _state(conn)
        print(f"Done: {len(rows)} presets.")
        for name, bands in rows:
            print(f"  {name}: {bands}")


if __name__ == '__main__':
    main()
