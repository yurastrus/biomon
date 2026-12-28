# SPDX-License-Identifier: AGPL-3.0-only
"""
ct_db: observations.min_voters, how many people must vote before a series that
an admin returned for identification may close again (NULL = no extra demand).

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.init_return_for_identification            # Windows, dry run
    venv/bin/python -m scripts.init_return_for_identification --apply        # Linux, apply

Order: run BEFORE deploying the code, the model declares the column. ct_db is
shared, so one run serves both biomon and myproject. Idempotent.
"""
import sys

from sqlalchemy import text

from app import create_app
from app.camera_traps.database import get_ct_engine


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
                "WHERE table_name = 'observations' AND column_name = 'min_voters'")).scalar()
            if exists:
                print("Column observations.min_voters is already there. Nothing to do.")
            elif apply:
                conn.execute(text("SET LOCAL lock_timeout = '5s'"))
                conn.execute(text("ALTER TABLE observations ADD COLUMN min_voters INTEGER"))
                print("Column added.")
            else:
                print("Would add observations.min_voters INTEGER (nullable).")
                print("DRY RUN: nothing changed. Add --apply to execute.")


if __name__ == '__main__':
    main()
