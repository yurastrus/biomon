# SPDX-License-Identifier: AGPL-3.0-only
"""
Switch PAM verification to the weighted closing rule (app/pam/consensus.py):
apply migration 0012 (pam_settings, pam_verifier_weights, new trigger), seed
the threshold and k, and fill the weights table.

Run from the project root (DRY RUN by default, nothing is changed):
    venv/Scripts/python -m scripts.init_pam_weighted_consensus                       # dry run
    venv/bin/python -m scripts.init_pam_weighted_consensus --apply                   # migration + seeds
    venv/bin/python -m scripts.init_pam_weighted_consensus --apply --fill-weights    # ... and switch on

--threshold X / --k Y seed a key only when it is absent (defaults 1.49 / 10);
an existing value (set on /<lang>/pam/admin/verifier-weights) is never
overwritten.

Order: either before or after the code. Until the weights table has rows the
trigger keeps the 2/3 majority rule exactly, so --apply alone changes no
verdict; --fill-weights (or the admin button) is what switches the rule on.
The dry run prints what the weighted rule would do on the current data.
"""
import os
import sys

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, '.env'))
sys.path.insert(0, ROOT)

from app.pam.consensus import (EXPERIENCE_K_DEFAULT, WEIGHTED_THRESHOLD_DEFAULT,  # noqa: E402
                               closing_decision, majority_decision, verifier_weight)
from app.pam.verifier_weights import TABLE, compute, refresh, segment_votes  # noqa: E402

MIGRATION = os.path.join(ROOT, 'app', 'pam', 'migrations', '0012_weighted_consensus.sql')


def arg(flag, default):
    if flag in sys.argv:
        return float(sys.argv[sys.argv.index(flag) + 1])
    return default


def preview(conn, threshold, k):
    """What the weighted rule would do with the weights as they would be now."""
    graded = compute(conn)
    weights = {key: verifier_weight(c, n, k) for key, (n, c) in graded.items()}
    votes = segment_votes(conn)
    status = dict(conn.execute(text('SELECT id, status FROM segments')).fetchall())
    closed_now = same = waits = new = 0
    for seg, (sp, v) in votes.items():
        old = majority_decision(v)
        dec = closing_decision(v, lambda u, sp=sp: weights.get((u, sp), 0.0), threshold)
        if old is not None:
            closed_now += 1
            same += dec == old
            waits += dec is None
        elif dec is not None:
            new += 1
    pending_two = sum(1 for seg, (sp, v) in votes.items()
                      if status.get(seg) == 'pending' and len(v) >= 2)
    print(f'people x species records: {len(graded)}')
    print(f'segments the 2/3 rule closes: {closed_now}; weighted rule: same verdict {same}, '
          f'would wait {waits}, newly closed {new}')
    print(f'pending segments with >= 2 votes now: {pending_two}')
    print('closed segments are never recomputed; only new votes and the "recheck" button use the rule')


def main():
    apply = '--apply' in sys.argv
    fill = '--fill-weights' in sys.argv
    threshold = arg('--threshold', WEIGHTED_THRESHOLD_DEFAULT)
    k = arg('--k', EXPERIENCE_K_DEFAULT)
    if not 1.0 <= threshold <= 3.0 or not 0 <= k <= 100:
        sys.exit('threshold must be 1.0..3.0, k 0..100')
    engine = create_engine(os.environ['PAM_DATABASE_URL'])
    with engine.connect() as conn:
        has_settings = conn.execute(text("SELECT to_regclass('pam_settings')")).scalar()
        has_weights = conn.execute(text(f"SELECT to_regclass('{TABLE}')")).scalar()
        rows = conn.execute(text(f'SELECT COUNT(*) FROM {TABLE}')).scalar() if has_weights else 0
        stored = dict(conn.execute(text('SELECT key, value FROM pam_settings')).fetchall()) \
            if has_settings else {}
        print(f'pam_settings: {"exists" if has_settings else "missing"} {stored}')
        print(f'{TABLE}: {"exists" if has_weights else "missing"}, {rows} rows')
        preview(conn, float(stored.get('weighted_consensus_threshold', threshold)),
                float(stored.get('verifier_experience_k', k)))
        conn.rollback()
    if not apply:
        print(f'would apply {os.path.basename(MIGRATION)}, seed (absent keys only) '
              f'threshold={threshold} k={k}' + (', fill weights' if fill else ''))
        print('DRY RUN: nothing changed. Re-run with --apply [--fill-weights].')
        return
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '5s'"))
        conn.exec_driver_sql(open(MIGRATION, encoding='utf-8').read())
        for key, val in (('weighted_consensus_threshold', threshold),
                         ('verifier_experience_k', k)):
            done = conn.execute(text(
                "INSERT INTO pam_settings (key, value, updated_at, updated_by) "
                "VALUES (:k, :v, now(), 'init_pam_weighted_consensus') "
                "ON CONFLICT (key) DO NOTHING"), {'k': key, 'v': f'{val:g}'}).rowcount
            print(f'{key}: {"set to " + format(val, "g") if done else "already stored, left as it is"}')
    print('migration 0012 applied')
    if fill:
        n = refresh(engine)
        print(f'weights filled: {n} rows (weighted rule is on)' if n is not None
              else 'another worker is refreshing the weights; nothing done')
    print('done')


if __name__ == '__main__':
    main()
