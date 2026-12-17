# SPDX-License-Identifier: AGPL-3.0-only
"""
Coordinate quality of locations (app/camera_traps/coord_quality.py,
app/pam/coord_quality.py): add coordinate_uncertainty_m and coordinate_category
to ct_db.locations and pam_db.locations, and the territory_centroids table to
ct_db.

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.init_coord_quality              # dry run
    venv/bin/python -m scripts.init_coord_quality --apply          # columns + checks + table
    ... --only ct | --only pam                                     # one database

Every existing location gets 20 m and 'exact' through the column defaults
(a catalogue change, no table rewrite). With those values every spatial filter
passes every location, so no result changes until a centroid location exists.

Order: BEFORE the code. The CT model declares the columns, so the new code fails
without them; the old code ignores them. Idempotent. ct_db is shared with
/var/www/myproject, which keeps working on the old code.

DDL on locations can wait behind an idle-in-transaction worker: lock_timeout
makes it fail fast (LockNotAvailable); just rerun a minute later.
"""
import os
import sys

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, '.env'))
sys.path.insert(0, ROOT)

from app.camera_traps import coord_quality as ct_cq  # noqa: E402
from app.pam import coord_quality as pam_cq  # noqa: E402

TARGETS = {
    'ct': ('CT_DATABASE_URL', ct_cq),
    'pam': ('PAM_DATABASE_URL', pam_cq),
}


def status(conn, cq):
    cols = {r[0] for r in conn.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = :t AND column_name IN (:a, :b)"),
        {'t': cq.TABLE, 'a': cq.UNCERTAINTY, 'b': cq.CATEGORY})}
    has = cols == {cq.UNCERTAINTY, cq.CATEGORY}
    total = conn.execute(text(f'SELECT COUNT(*) FROM {cq.TABLE}')).scalar()
    centroid_table = conn.execute(text(
        "SELECT to_regclass('public.territory_centroids') IS NOT NULL")).scalar()
    summary = []
    if has:
        summary = conn.execute(text(
            f'SELECT {cq.CATEGORY}, {cq.UNCERTAINTY}, COUNT(*) FROM {cq.TABLE} '
            f'GROUP BY 1, 2 ORDER BY 1, 2')).fetchall()
    return has, total, centroid_table, summary


def report(name, conn, cq):
    has, total, centroid_table, summary = status(conn, cq)
    line = (f'[{name}] locations {total}; columns {"present" if has else "MISSING"}')
    if name == 'ct':
        line += f'; territory_centroids {"present" if centroid_table else "MISSING"}'
    print(line)
    for cat, unc, n in summary:
        print(f'[{name}]   {cat:20s} {unc:>7} m  {n} location(s)')
    return has


def run(name, apply):
    env, cq = TARGETS[name]
    url = os.environ.get(env)
    if not url:
        print(f'[{name}] {env} not set, skipped')
        return
    engine = create_engine(url)
    with engine.connect() as conn:
        report(name, conn, cq)
    if not apply:
        print(f'[{name}] dry run: would run {len(cq.ddl_statements())} idempotent statement(s); '
              f'existing rows get {cq.LEGACY_UNCERTAINTY_M} m, {cq.CATEGORY_EXACT!r}')
        return
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '10s'"))
        for stmt in cq.ddl_statements():
            conn.execute(text(stmt))
    print(f'[{name}] applied')
    with engine.connect() as conn:
        report(name, conn, cq)


def main():
    apply = '--apply' in sys.argv
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    if only and only not in TARGETS:
        sys.exit('--only ct | pam')
    for name in TARGETS:
        if only in (None, name):
            run(name, apply)


if __name__ == '__main__':
    main()
