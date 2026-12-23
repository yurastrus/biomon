# SPDX-License-Identifier: AGPL-3.0-only
"""
Cheremoskyi NNP 1607 winter 2023-24 (loc 3124, 33 photos): the camera clock had
AM/PM swapped (12:41 AM in full daylight, 1:47 PM in darkness). Add 12 h, as
approved by the user on 2026-12-23. time_offset_seconds = 43200 keeps the camera
time recoverable (captured_at - offset); that is also the way to undo it.

    venv/Scripts/python -m scripts.fix_ct_1607_clock [--apply]
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import os

import sqlalchemy as sa
from dotenv import load_dotenv

BATCH, LOC, N, SHIFT = '8b2fb0f7-bce2-4249-8bdf-70a7e4b1cb2e', 3124, 33, 43200


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c, c.begin() as tx:
        def q(sql, **k):
            return c.execute(sa.text(sql), k)
        q("SET LOCAL lock_timeout = '10s'")
        b = q('select location_id, time_offset_seconds from upload_batches where id = :b for update', b=BATCH).one()
        assert tuple(b) == (LOC, 0), 'already shifted'
        r = q("""update photos set captured_at = captured_at + make_interval(secs => :s)
                  where upload_batch_id = :b returning observation_id""", s=SHIFT, b=BATCH).all()
        obs = sorted({x[0] for x in r})
        assert len(r) == N and q('select count(*) from photos where observation_id = any(:o)', o=obs).scalar() == N
        q("""update observations set series_start_time = series_start_time + make_interval(secs => :s),
                    series_end_time = series_end_time + make_interval(secs => :s) where id = any(:o)""", s=SHIFT, o=obs)
        q('update upload_batches set time_offset_seconds = :s where id = :b', s=SHIFT, b=BATCH)
        print(tuple(q("""select count(*), min(p.captured_at)::text, max(p.captured_at)::text,
                bool_and(p.captured_at between o.series_start_time and o.series_end_time) in_series,
                bool_and((p.captured_at at time zone 'UTC')::date between d.start_date and d.end_date) in_deployment
            from photos p join observations o on o.id = p.observation_id join deployments d on d.id = 171
            where o.location_id = :l""", l=LOC).one()))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
    print('APPLIED')


if __name__ == '__main__':
    main()
