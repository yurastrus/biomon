# SPDX-License-Identifier: AGPL-3.0-only
"""
Five summer 2025 locations whose camera clock was never set, so every photo lay
outside its deployment. The shift is known from both ends: the last frame of the
installation series and of the removal series against the start and end time in
the deployment (park report, ARD Excel). Both ends give the same number of days
and agree within 12 minutes.

  Drevlianskyi 0405, 0406, 0407: factory year 2020; 0419: January 2026.
      shift = mean of both ends rounded to the minute (error up to ~6 min)
  Zacharovanyi Krai 1703: time of day right, date wrong; exactly +348 days

time_offset_seconds stores the shift, so captured_at - offset is the camera time.

    venv/Scripts/python -m scripts.fix_ct_2025_summer_clocks [--apply]
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import os
from datetime import datetime, timedelta

import sqlalchemy as sa
from dotenv import load_dotenv

# loc: (batch, photos, camera time at installation, at removal, whole days only)
CAMS = {
    1589: ('8803fd45-cf1e-4521-861c-15d65849ca4e', 2613, '2020-02-04 03:33:36', '2020-05-02 06:38:01', False),
    1594: ('c8f44136-db56-413a-8f7f-15c4e7afd9e7', 2163, '2020-02-03 03:39:59', '2020-04-28 06:37:06', False),
    1610: ('a27ece8b-01b7-43b3-a04c-33d82e440f12', 918, '2020-02-04 04:36:28', '2020-05-04 02:53:24', False),
    1606: ('b4dc7629-7402-4148-bb4d-5938d4bed385', 1083, '2026-01-06 22:27:30', '2026-03-19 02:15:41', False),
    1473: ('fdfb2f8c-aadf-4e8b-801c-5b8506ee9a1c', 167, '2024-07-17 13:39:36', '2024-11-03 13:19:34', True),
}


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
        for loc, (batch, n, cam_a, cam_b, whole_days) in CAMS.items():
            d = q('select * from deployments where location_id = :l', l=loc).one()
            a = datetime.combine(d.start_date, d.start_time) - datetime.fromisoformat(cam_a)
            b = datetime.combine(d.end_date, d.end_time) - datetime.fromisoformat(cam_b)
            assert abs(a - b) <= timedelta(minutes=12), (loc, a, b)
            mean = (a + (b - a) / 2).total_seconds()
            unit = 86400 if whole_days else 60
            shift = round(mean / unit) * unit
            u = q('select location_id, time_offset_seconds from upload_batches where id = :b for update', b=batch).one()
            assert tuple(u) == (loc, 0), ('already shifted', loc)
            # both human series must really be there at the stated camera times
            assert q("""select count(distinct captured_at) from photos where upload_batch_id = :b
                        and captured_at at time zone 'UTC' in (cast(:x as timestamp), cast(:y as timestamp))""", b=batch, x=cam_a, y=cam_b).scalar() == 2, loc
            r = q("""update photos set captured_at = captured_at + make_interval(secs => :s)
                      where upload_batch_id = :b returning observation_id""", s=shift, b=batch).all()
            obs = sorted({x[0] for x in r})
            assert len(r) == n and q('select count(*) from photos where observation_id = any(:o)', o=obs).scalar() == n, loc
            q("""update observations set series_start_time = series_start_time + make_interval(secs => :s),
                        series_end_time = series_end_time + make_interval(secs => :s) where id = any(:o)""", s=shift, o=obs)
            q('update upload_batches set time_offset_seconds = :s where id = :b', s=shift, b=batch)
            chk = q("""select count(*) photos, min(p.captured_at)::timestamp(0)::text a, max(p.captured_at)::timestamp(0)::text b,
                    count(*) filter (where (p.captured_at at time zone 'UTC')::date not between :x and :y) outside,
                    bool_and(p.captured_at between o.series_start_time and o.series_end_time) in_series
                from photos p join observations o on o.id = p.observation_id where o.location_id = :l""", l=loc, x=d.start_date, y=d.end_date).one()
            print(d.name, '| ends', a, '/', b, '| shift', shift, timedelta(seconds=shift), '|', tuple(chk))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
    print('APPLIED')


if __name__ == '__main__':
    main()
