# SPDX-License-Identifier: AGPL-3.0-only
"""
Spectrogram presets and per-user settings in pam_db:
app/pam/migrations/0015_spectrogram_presets.sql (global presets table + seed) and
0016_spectrogram_user_presets.sql (personal presets, per-user settings table).

    venv/Scripts/python -m scripts.init_pam_spectrogram_presets            # dry run: shows what exists
    venv/bin/python -m scripts.init_pam_spectrogram_presets --apply        # create + seed (idempotent)

Order does not matter: without the tables the verification page works, offers no
presets and keeps settings in the browser only. Seed rows are added only while the
table is empty.
"""
import argparse
import os

from app import create_app
from app.pam.utils import get_pam_engine

_DIR = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations')
_SQL = ['0015_spectrogram_presets.sql', '0016_spectrogram_user_presets.sql']


def _state(conn):
    exists = conn.exec_driver_sql(
        "SELECT to_regclass('public.pam_spectrogram_presets') IS NOT NULL").scalar()
    if not exists:
        return False, [], False
    owner = conn.exec_driver_sql(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = "
        "'pam_spectrogram_presets' AND column_name = 'owner_user_id')").scalar()
    settings = conn.exec_driver_sql(
        "SELECT to_regclass('public.pam_spectrogram_user_settings') IS NOT NULL").scalar()
    where = 'WHERE owner_user_id IS NULL' if owner else ''
    rows = conn.exec_driver_sql(
        f"SELECT name_uk, bands::text FROM pam_spectrogram_presets {where} ORDER BY sort_order, id").fetchall()
    return True, rows, bool(owner and settings)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    app = create_app()
    with app.app_context():
        engine = get_pam_engine()
        print(f"pam_db: {engine.url}")
        with engine.connect() as conn:
            exists, rows, personal = _state(conn)
        print(f"  pam_spectrogram_presets: {'exists, ' + str(len(rows)) + ' global presets' if exists else 'missing'}")
        print(f"  personal presets + pam_spectrogram_user_settings: {'yes' if personal else 'missing'}")
        if not args.apply:
            print("Dry run. Re-run with --apply to create / update the tables (and seed the presets).")
            return
        with engine.begin() as conn:
            for name in _SQL:
                with open(os.path.abspath(os.path.join(_DIR, name)), 'r', encoding='utf-8') as f:
                    conn.exec_driver_sql(f.read().replace('BEGIN;', '').replace('COMMIT;', ''))
        with engine.connect() as conn:
            exists, rows, personal = _state(conn)
        print(f"Done: {len(rows)} global presets, personal presets and settings {'ready' if personal else 'MISSING'}.")
        for name, bands in rows:
            print(f"  {name}: {bands}")


if __name__ == '__main__':
    main()
