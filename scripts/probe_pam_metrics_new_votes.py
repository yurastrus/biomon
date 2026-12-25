"""Dry run of the weekly PAM accuracy metrics refresh (read-only).

Lists the (species, model) pairs `python -m app.pam.analytics_job` would
recalculate and compares the new metrics with the current rows.

    venv/Scripts/python -m scripts.probe_pam_metrics_new_votes
"""
import time

from sqlalchemy import text

from app import create_app
from app.pam import pam_evaluation_utils as ev


class ReadOnly:
    """Connection proxy: selects pass, evaluation writes are skipped."""

    def __init__(self, conn):
        self._conn = conn
        conn.execute(text("SET TRANSACTION READ ONLY"))

    def execute(self, stmt, params=None):
        if str(stmt).lstrip().upper().startswith(('UPDATE', 'INSERT')):
            if 'precision_score' in (params or {}):
                rows.append(params)
            return None
        return self._conn.execute(stmt, params or {})

    def __getattr__(self, name):
        return getattr(self._conn, name)


rows = []


def main():
    connect = ev.get_pam_db_connection
    ev.get_pam_db_connection = lambda: ReadOnly(connect())
    with create_app().app_context():
        t0 = time.time()
        result = ev.recalculate_all_metrics(None, only_new_votes=True)
        print(f"{time.time() - t0:.0f} s, success={result['success']}, "
              f"recalculated={result.get('calculated_count')}, skipped={result.get('failed_species')}, "
              f"error={result.get('error')}")
        conn = connect()
        try:
            old = {(r.species_id, r.model_id): r for r in conn.execute(text(
                "SELECT e.*, s.scientific_name FROM evaluation e JOIN species s USING (species_id) WHERE is_current"))}
        finally:
            conn.close()
    fmt = lambda v: '-' if v is None else f'{float(v):.3f}'
    for r in rows:
        o = old.get((r['species_id'], r['model_id']))
        print(f"{(o.scientific_name if o else r['species_id'])!s:32} model {r['model_id']}  "
              f"n {o.total_samples if o else '-'} -> {r['total_samples']}  "
              f"precision {fmt(o and o.precision_score)} -> {fmt(r['precision_score'])}  "
              f"p0.95 {fmt(o and o.p0_95_threshold)} -> {fmt(r['p0_95_threshold'])}")


if __name__ == '__main__':
    main()
