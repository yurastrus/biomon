# SPDX-License-Identifier: AGPL-3.0-only
"""
Migration 0019 in pam_db (app/pam/migrations/0019_segment_selection.sql) and the
backfill of segments.selection_method.

    venv/bin/python -m scripts.init_pam_segment_selection            # dry run
    venv/bin/python -m scripts.init_pam_segment_selection --apply    # columns + backfill

Owner's rule (2026-12-24): segments uploaded before cutting by priority appeared
are 'random', later ones are 'priority'. The boundary is the commit that added it
(shared-pam 7591cf5, 2026-11-15 19:37:53 +0200). upload_date has no time zone and
holds the server's local time, so --cutoff is in that time; the default assumes
UTC. Only rows still NULL are filled, so a second run never relabels anything.
Run BEFORE deploying the code, and once more after it: segments uploaded in
between by the old code have no method.
"""
import argparse
import os
from datetime import datetime

from sqlalchemy import text

from app import create_app
from app.pam.utils import get_pam_engine

_SQL = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                    '0019_segment_selection.sql')
DEFAULT_CUTOFF = '2026-11-15 17:37:53'


def _has_column(conn):
    return bool(conn.execute(text(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() "
        "AND table_name = 'segments' AND column_name = 'selection_method'")).scalar())


def plan(conn, cutoff):
    """{method: (segments, segments with a vote)} the backfill would set."""
    todo = 'seg.selection_method IS NULL' if _has_column(conn) else 'TRUE'
    rows = conn.execute(text(f"""
        SELECT CASE WHEN seg.upload_date < :cutoff THEN 'random'
                    WHEN seg.upload_date >= :cutoff THEN 'priority' END AS method,
               COUNT(*),
               COUNT(*) FILTER (WHERE EXISTS (
                   SELECT 1 FROM segment_verifications sv
                   WHERE sv.segment_id = seg.id AND sv.verification_result IS NOT NULL))
        FROM segments seg WHERE {todo} GROUP BY 1"""), {'cutoff': cutoff}).fetchall()
    return {r[0]: (r[1], r[2]) for r in rows}


def apply(engine, cutoff):
    """Create the columns and fill the NULLs. Returns rows filled."""
    with open(os.path.abspath(_SQL), 'r', encoding='utf-8') as f:
        body = f.read().replace('BEGIN;', '').replace('COMMIT;', '')
    with engine.begin() as conn:
        conn.exec_driver_sql(body)
        return conn.execute(text("""
            UPDATE segments
            SET selection_method = CASE WHEN upload_date < :cutoff THEN 'random' ELSE 'priority' END
            WHERE selection_method IS NULL AND upload_date IS NOT NULL"""),
            {'cutoff': cutoff}).rowcount


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--cutoff', type=datetime.fromisoformat,
                    default=datetime.fromisoformat(DEFAULT_CUTOFF),
                    help=f'server local time, default {DEFAULT_CUTOFF}')
    args = ap.parse_args()
    app = create_app()
    with app.app_context():
        engine = get_pam_engine()
        print(f'pam_db: {engine.url}')
        with engine.connect() as conn:
            print(f"  server time zone: {conn.execute(text('SHOW timezone')).scalar()}")
            for method, (n, voted) in sorted(plan(conn, args.cutoff).items(), key=str):
                print(f"  {method or 'no upload date, stays unknown'}: "
                      f'{n} segments, {voted} with votes')
        if not args.apply:
            print('Dry run. Re-run with --apply.')
            return
        print(f'Done: {apply(engine, args.cutoff)} segments filled.')


if __name__ == '__main__':
    main()
