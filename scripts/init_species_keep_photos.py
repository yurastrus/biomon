# SPDX-License-Identifier: AGPL-3.0-only
"""
ct_db: species.keep_photos, which species keep their thumbnails for good.

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.init_species_keep_photos            # Windows, dry run
    venv/bin/python -m scripts.init_species_keep_photos --apply        # Linux, apply

Adds the column (TRUE for everybody) and, only when it is created, sets FALSE
for "empty" (-1) and "human" (-5): their completed series are deleted by the
nightly cleanup. Later runs never touch the owner's choices, which are made
in the edit form on /<lang>/camera-traps/admin/species.

Order: run BEFORE deploying the code, the model declares the column. ct_db is
shared, so one run serves both biomon and myproject.
"""
import sys

from sqlalchemy import text

from app import create_app
from app.camera_traps.database import get_ct_engine

DELETED_BY_DEFAULT = (-1, -5)


def main():
    apply = '--apply' in sys.argv
    app = create_app()
    with app.app_context():
        with get_ct_engine().begin() as conn:
            where = conn.execute(text(
                "SELECT current_database(), inet_server_port()")).fetchone()
            print(f"Database: {where[0]} on server port {where[1]}")
            exists = conn.execute(text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = 'species' AND column_name = 'keep_photos'")).scalar()
            if exists:
                print("Column species.keep_photos is already there. Nothing to do.")
            elif apply:
                conn.execute(text("SET LOCAL lock_timeout = '5s'"))
                conn.execute(text("ALTER TABLE species ADD COLUMN keep_photos "
                                  "BOOLEAN NOT NULL DEFAULT TRUE"))
                conn.execute(text("UPDATE species SET keep_photos = FALSE WHERE id IN (-1, -5)"))
                print("Column added.")
            else:
                print("Would add species.keep_photos BOOLEAN NOT NULL DEFAULT TRUE "
                      f"and set FALSE for ids {DELETED_BY_DEFAULT}.")
                print("DRY RUN: nothing changed. Add --apply to execute.")
            where = 'NOT keep_photos' if exists or apply else 'id IN (-1, -5)'
            print("Photos deleted at night for:")
            for r in conn.execute(text(
                    f"SELECT id, scientific_name, common_name_ua FROM species WHERE {where} ORDER BY id DESC")):
                print(f"   {r[0]}: {r[1]} / {r[2]}")


if __name__ == '__main__':
    main()
