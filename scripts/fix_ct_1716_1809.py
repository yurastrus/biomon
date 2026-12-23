# SPDX-License-Identifier: AGPL-3.0-only
"""
Two one-off CT corrections approved by the user on 2026-12-23.

1. KBR 1716: the 2025_Summer batch f0dc08fc (loc 1501) also holds 73 frames of
   30.06-18.08.2024 left on the card. All stamps read 2024 / 1716. Their series
   move to 2024_Summer 1716 (loc 3179) in a new batch. Times do not change.
2. KNNP 1809 winter 2023-24 (loc 3148, batch aabec038): camera clock 3 h slow,
   estimated from light levels. captured_at and series times get +3 h,
   time_offset_seconds = 10800, so the camera time stays recoverable.

Series, identifications and AI predictions keep their ids; system_filename is
not renamed (files are served by photo id).

    venv/Scripts/python -m scripts.fix_ct_1716_1809 [--apply]
Old values go to logs/fix_ct_1716_1809_<stamp>.json. Reads CT_DATABASE_URL (PROD).
"""
import argparse
import json
import os
import uuid
from datetime import datetime

import sqlalchemy as sa
from dotenv import load_dotenv

B1716, SRC, DST, N1716 = 'f0dc08fc-fae8-493a-b247-211b9251c095', 1501, 3179, 73
B1809, L1809, N1809, SHIFT = 'aabec038-012a-4b26-ae13-6423937f53bf', 3148, 319, 10800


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
        old = {}
        # 1. move the 2024 series
        b = dict(q('select * from upload_batches where id = :b for update', b=B1716).mappings().one())
        assert b['location_id'] == SRC and b['time_offset_seconds'] == 0
        ph = q("""select id, observation_id o from photos where upload_batch_id = :b
                   and captured_at >= '2024-06-08' and captured_at < '2024-08-19'""", b=B1716).all()
        pids, oids = [p.id for p in ph], sorted({p.o for p in ph})
        assert len(pids) == N1716
        assert q('select count(*) from photos where observation_id = any(:o)', o=oids).scalar() == N1716
        assert q('select count(*) from observations where id = any(:o) and location_id = :s', o=oids, s=SRC).scalar() == len(oids)
        assert q("""select count(*) from photos p join observations o on o.id = p.observation_id
                     join photos n on n.id = any(:i) and n.captured_at = p.captured_at and n.original_filename = p.original_filename
                    where o.location_id = :d""", i=pids, d=DST).scalar() == 0, 'duplicates at the target'
        new = str(uuid.uuid4())
        nb = dict(b, id=new, location_id=DST, total_files=N1716, processed_files=N1716)
        q(f"insert into upload_batches ({', '.join(b)}) values ({', '.join(':' + k for k in b)})", **nb)
        q("""update upload_batches set total_files = total_files - :n, processed_files = processed_files - :n
              where id = :b""", n=N1716, b=B1716)
        q('update photos set upload_batch_id = :n where id = any(:i)', n=new, i=pids)
        q('update observations set location_id = :d where id = any(:o)', d=DST, o=oids)
        for loc, d in ((SRC, -N1716), (DST, N1716)):
            q('update locations set photo_count = photo_count + :d where id = :l', d=d, l=loc)
        old['1716'] = {'batch': {k: str(v) for k, v in b.items()}, 'new_batch': new, 'photos': pids, 'observations': oids}
        # 2. shift 1809
        b2 = dict(q('select * from upload_batches where id = :b for update', b=B1809).mappings().one())
        assert b2['location_id'] == L1809 and b2['time_offset_seconds'] == 0, 'already shifted'
        r = q('update photos set captured_at = captured_at + make_interval(secs => :s) where upload_batch_id = :b returning id, observation_id',
              s=SHIFT, b=B1809).all()
        o2 = sorted({x.observation_id for x in r})
        assert len(r) == N1809 and q('select count(*) from photos where observation_id = any(:o)', o=o2).scalar() == N1809
        q("""update observations set series_start_time = series_start_time + make_interval(secs => :s),
                    series_end_time = series_end_time + make_interval(secs => :s) where id = any(:o)""", s=SHIFT, o=o2)
        q('update upload_batches set time_offset_seconds = :s where id = :b', s=SHIFT, b=B1809)
        old['1809'] = {'batch': B1809, 'shift_seconds': SHIFT, 'photos': len(r), 'observations': o2}

        for x in q("""select o.location_id, count(distinct p.id) photos, count(distinct o.id) series, min(p.captured_at)::text, max(p.captured_at)::text,
                             max(l.photo_count) photo_count, bool_and(p.captured_at between o.series_start_time and o.series_end_time) inside,
                             bool_and(exists(select 1 from deployments d where d.location_id = l.id
                                 and (p.captured_at at time zone 'UTC')::date between d.start_date and d.end_date)) in_deployment
                        from observations o join photos p on p.observation_id = o.id join locations l on l.id = o.location_id
                       where o.location_id = any(:l) group by 1 order by 1""", l=[SRC, DST, L1809]):
            print(tuple(x))
        print('series moved', len(oids), '| new batch', new)
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/fix_ct_1716_1809_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(old, f)
        print('old values:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
