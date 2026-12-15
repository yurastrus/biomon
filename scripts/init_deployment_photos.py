# SPDX-License-Identifier: AGPL-3.0-only
"""
Deployment photos on service visits (2026-12): table service_visit_photos in
ct_db and in pam_db, and the folders the files go to.

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.init_deployment_photos            # Windows, dry run
    venv/bin/python -m scripts.init_deployment_photos --apply        # Linux, apply
    ... --apply --only ct | --only pam                               # one database

What it does (idempotent, one transaction per database):
    1. CREATE TABLE IF NOT EXISTS service_visit_photos (FK to service_visits
       ON DELETE CASCADE) + two indexes. A new empty table: no lock on
       existing tables beyond the FK's brief SHARE ROW EXCLUSIVE on
       service_visits.
    2. Creates <root>/camera_traps and <root>/pam (root printed below).

Order: before or after the code, either works. Without the table the pages
show no photos and the upload routes answer 503; the table is picked up within
a minute, no reload needed. ct_db is shared by biomon and myproject: one run
covers both hosts.
"""
import os
import sys

from sqlalchemy import text

from app import create_app


def _run(label, engine, ddl, apply):
    with engine.connect() as conn:
        where = conn.execute(text("SELECT current_database(), inet_server_port()")).fetchone()
        exists = conn.execute(text("SELECT to_regclass('service_visit_photos')")).scalar() is not None
        print(f"[{label}] {where[0]} on port {where[1]}: service_visit_photos "
              f"{'present' if exists else 'missing'}")
    if not apply:
        return
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '5s'"))
        conn.exec_driver_sql(ddl)
    print(f"[{label}] applied.")


def main():
    apply = '--apply' in sys.argv
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    app = create_app()
    with app.app_context():
        from app.camera_traps import deployment_photos as ct_photos
        from app.pam import deployment_photos as pam_photos

        targets = []
        if only in (None, 'ct'):
            from app.camera_traps.database import get_ct_engine
            targets.append(('ct', get_ct_engine(), ct_photos))
        if only in (None, 'pam'):
            from app.pam.utils import get_pam_engine
            targets.append(('pam', get_pam_engine(), pam_photos))

        for label, engine, mod in targets:
            _run(label, engine, mod.DDL, apply)
            folder = os.path.join(mod.photos_root(), mod.MODULE_FOLDER)
            print(f"[{label}] files go to {folder} "
                  f"({'exists' if os.path.isdir(folder) else 'missing'})")
            if apply:
                os.makedirs(folder, exist_ok=True)

        if not apply:
            print("\nDRY RUN. Run with --apply to create the tables and folders.")


if __name__ == '__main__':
    main()
