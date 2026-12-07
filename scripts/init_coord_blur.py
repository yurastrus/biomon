# SPDX-License-Identifier: AGPL-3.0-only
"""
Blurred location coordinates (app/camera_traps/coord_privacy.py,
app/pam/coord_privacy.py): add the shifted columns to ct_db.locations and
pam_db.locations, install the trigger that keeps them filled, and fill them.

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.init_coord_blur                     # dry run
    venv/bin/python -m scripts.init_coord_blur --apply                 # columns + trigger + fill empty
    venv/bin/python -m scripts.init_coord_blur --apply --recompute     # new shifted point for EVERY location
    ... --only ct | --only pam                                         # one database

Distance: BLUR_DISTANCE_M in each coord_privacy.py (100 m). After changing it,
run with --apply --recompute; --apply alone re-creates the trigger with the new
distance but keeps the shifted points already stored.

Order: BEFORE the code. The CT model declares the columns and the PAM queries
select them, so the new code fails without them. The old code ignores them.
Idempotent. ct_db is shared with /var/www/myproject: until that site gets the
new shared-ct code it keeps showing exact points.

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

from app.camera_traps import coord_privacy as ct_cp  # noqa: E402
from app.pam import coord_privacy as pam_cp  # noqa: E402

TARGETS = {
    'ct': ('CT_DATABASE_URL', ct_cp),
    'pam': ('PAM_DATABASE_URL', pam_cp),
}

# Metres per degree of latitude, as in the trigger.
M_PER_DEG = 111320.0


def status(conn, cp):
    has = conn.execute(text(
        "SELECT COUNT(*) FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = :t AND column_name IN (:a, :b)"),
        {'t': cp.TABLE, 'a': cp.LAT_PUB, 'b': cp.LON_PUB}).scalar() == 2
    trig = conn.execute(text(
        "SELECT obj_description(p.oid) FROM pg_proc p WHERE p.proname = :f"),
        {'f': cp.FUNCTION}).scalar()
    total = conn.execute(text(f'SELECT COUNT(*) FROM {cp.TABLE}')).scalar()
    empty = (conn.execute(text(
        f'SELECT COUNT(*) FROM {cp.TABLE} WHERE {cp.LAT} IS NOT NULL '
        f'AND ({cp.LAT_PUB} IS NULL OR {cp.LON_PUB} IS NULL)')).scalar() if has else total)
    return has, trig, total, empty


def distances(conn, cp):
    """min / max metres between true and shifted points (equirectangular)."""
    row = conn.execute(text(f"""
        SELECT MIN(d), MAX(d), COUNT(*) FROM (
            SELECT sqrt(power(({cp.LAT_PUB} - {cp.LAT}) * {M_PER_DEG}, 2)
                      + power(({cp.LON_PUB} - {cp.LON}) * {M_PER_DEG}
                              * cos(radians({cp.LAT}::double precision)), 2)) AS d
            FROM {cp.TABLE} WHERE {cp.LAT_PUB} IS NOT NULL) q""")).fetchone()
    return row


def run(name, apply, recompute):
    env, cp = TARGETS[name]
    url = os.environ.get(env)
    if not url:
        print(f'[{name}] {env} not set, skipped')
        return
    engine = create_engine(url)
    with engine.connect() as conn:
        has, trig, total, empty = status(conn, cp)
        print(f'[{name}] locations {total}; columns {"present" if has else "MISSING"}; '
              f'trigger {trig or "MISSING"}; without shifted point {empty}; '
              f'distance in code {cp.BLUR_DISTANCE_M} m')
        if not apply:
            print(f'[{name}] dry run: would add columns, (re)create the trigger at '
                  f'{cp.BLUR_DISTANCE_M} m and fill '
                  f'{total if recompute else empty} location(s)')
            return
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '10s'"))
        for stmt in cp.ddl_statements():
            conn.execute(text(stmt))
        # NULL makes the trigger draw a point (coord_privacy._function_sql).
        where = '' if recompute else f' WHERE {cp.LAT_PUB} IS NULL OR {cp.LON_PUB} IS NULL'
        n = conn.execute(text(
            f'UPDATE {cp.TABLE} SET {cp.LAT_PUB} = NULL, {cp.LON_PUB} = NULL{where}')).rowcount
        print(f'[{name}] applied: trigger at {cp.BLUR_DISTANCE_M} m, {n} location(s) given a new point')
    with engine.connect() as conn:
        has, trig, total, empty = status(conn, cp)
        lo, hi, cnt = distances(conn, cp)
        print(f'[{name}] now: trigger {trig}; without shifted point {empty}; '
              f'shift {lo:.1f}..{hi:.1f} m over {cnt} location(s)')


def main():
    apply = '--apply' in sys.argv
    recompute = '--recompute' in sys.argv
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    if only and only not in TARGETS:
        sys.exit('--only ct | pam')
    for name in TARGETS:
        if only in (None, name):
            run(name, apply, recompute)


if __name__ == '__main__':
    main()
