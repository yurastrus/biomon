# SPDX-License-Identifier: AGPL-3.0-only
"""
Species proposals from /identify: table species_proposals and
identifications.proposal_id (2026-12).

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.init_species_proposals            # Windows, dry run
    venv/bin/python -m scripts.init_species_proposals --apply        # Linux, apply

What it does, in ONE transaction (idempotent):
    1. CREATE TABLE IF NOT EXISTS species_proposals (+ index on status).
    2. identifications.proposal_id INTEGER NULL, FK to species_proposals.
       Adding a nullable column without a default is a catalogue change only,
       no table rewrite, so it is instant on the 1M+ row table.
    3. Partial index on identifications(proposal_id) WHERE NOT NULL: empty
       today, so it builds instantly.

Order: run BEFORE deploying the code on either host (biomon, myproject):
the model declares the column, so every query on identifications would fail
without it. ct_db is shared, one run covers both.
ct_db is not Alembic-managed (create_all + one-off DDL, see init_time_offset).
DDL on CT tables may fail with LockNotAvailable (idle-in-transaction workers):
check pg_locks and simply run again a minute later.
"""
import sys

from sqlalchemy import text

from app import create_app
from app.camera_traps.database import get_ct_engine

DDL = [
    "SET LOCAL lock_timeout = '5s'",
    """CREATE TABLE IF NOT EXISTS species_proposals (
           id SERIAL PRIMARY KEY,
           common_name_ua VARCHAR(200),
           scientific_name VARCHAR(200),
           category VARCHAR(50) NOT NULL,
           status VARCHAR(20) NOT NULL DEFAULT 'pending',
           species_id INTEGER REFERENCES species(id),
           proposed_by INTEGER NOT NULL,
           created_at TIMESTAMP DEFAULT now(),
           resolved_by INTEGER,
           resolved_at TIMESTAMP
       )""",
    "CREATE INDEX IF NOT EXISTS idx_species_proposals_status ON species_proposals (status)",
    "ALTER TABLE identifications ADD COLUMN IF NOT EXISTS proposal_id INTEGER "
    "REFERENCES species_proposals(id)",
    "CREATE INDEX IF NOT EXISTS idx_identifications_proposal_id ON identifications (proposal_id) "
    "WHERE proposal_id IS NOT NULL",
]


def _state(conn):
    table = conn.execute(text("SELECT to_regclass('species_proposals')")).scalar() is not None
    column = conn.execute(text(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'identifications' AND column_name = 'proposal_id'")).scalar() is not None
    return table, column


def main():
    apply = '--apply' in sys.argv
    app = create_app()
    with app.app_context():
        engine = get_ct_engine()
        with engine.connect() as conn:
            where = conn.execute(text("SELECT current_database(), inet_server_port()")).fetchone()
            print(f"Database: {where[0]} on server port {where[1]}")
            table, column = _state(conn)
            print(f"species_proposals table: {'present' if table else 'missing'}")
            print(f"identifications.proposal_id: {'present' if column else 'missing'}")

        if not apply:
            print("\nDRY RUN. Would execute:")
            for stmt in DDL:
                print('  ' + ' '.join(stmt.split()))
            print("\nRun with --apply to change the database.")
            return

        with engine.begin() as conn:
            for stmt in DDL:
                conn.execute(text(stmt))
        with engine.connect() as conn:
            table, column = _state(conn)
        print(f"\nDone. table={'ok' if table else 'MISSING'}, column={'ok' if column else 'MISSING'}")


if __name__ == '__main__':
    main()
