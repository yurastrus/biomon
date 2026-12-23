# SPDX-License-Identifier: AGPL-3.0-only
"""
KBR 1716 follow-up (2026-12-23), part of the same card carry-over as fix_ct_1716_1809.

1. 15 control frames of 21.11-04.12.2024 (batch f0dc08fc, loc 1501, summer 2025)
   move to 2024-2025_Winter 1716 (loc 1380). They start on the park's reported
   winter start date, 21.11.2024. Clock 23:57 -> 11:57 (AM/PM, -12 h).
2. Summer 2025 deployment end: 2025-08-18 11:49 -> 2025-08-24 11:50. Daily control
   photos run to 23.08 and the last field frame is 24.08 11:50, as the park reported.

    venv/Scripts/python -m scripts.fix_ct_1716_season_2025 [--apply]
Reads CT_DATABASE_URL (PROD). Old values go to logs/.
"""
import argparse
import json
import os
import uuid
from datetime import datetime

import sqlalchemy as sa
from dotenv import load_dotenv

BATCH, SRC, DST, N, S = 'f0dc08fc-fae8-493a-b247-211b9251c095', 1501, 1380, 15, -43200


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
        b = dict(q('select * from upload_batches where id = :b for update', b=BATCH).mappings().one())
        ph = q("select id, observation_id o, captured_at::text t from photos where upload_batch_id = :b and captured_at < '2025-01-01'", b=BATCH).all()
        pids, oids = [p.id for p in ph], sorted({p.o for p in ph})
        assert len(pids) == N and q('select count(*) from photos where observation_id = any(:o)', o=oids).scalar() == N
        new = str(uuid.uuid4())
        nb = dict(b, id=new, location_id=DST, total_files=N, processed_files=N, time_offset_seconds=S)
        q(f"insert into upload_batches ({', '.join(b)}) values ({', '.join(':' + k for k in b)})", **nb)
        q('update upload_batches set total_files = total_files - :n, processed_files = processed_files - :n where id = :b', n=N, b=BATCH)
        q('update photos set upload_batch_id = :n, captured_at = captured_at + make_interval(secs => :s) where id = any(:i)', n=new, s=S, i=pids)
        q("""update observations set location_id = :d, series_start_time = series_start_time + make_interval(secs => :s),
                    series_end_time = series_end_time + make_interval(secs => :s) where id = any(:o)""", d=DST, s=S, o=oids)
        for loc, d in ((SRC, -N), (DST, N)):
            q('update locations set photo_count = photo_count + :d where id = :l', d=d, l=loc)
        r = q("""update deployments set end_date = '2025-08-24', end_time = '11:50', n_days_working = 91
                  where location_id = :s and end_date = '2025-08-18' returning id, n_days_calc""", s=SRC).all()
        assert len(r) == 1
        print('deployment', tuple(r[0]))
        for x in q("""select o.location_id, count(*), count(distinct o.id), min(p.captured_at)::text, max(p.captured_at)::text,
                             (select photo_count from locations l where l.id = o.location_id),
                             bool_and(p.captured_at between o.series_start_time and o.series_end_time)
                        from observations o join photos p on p.observation_id = o.id where o.location_id = any(:l) group by 1""", l=[SRC, DST]):
            print(tuple(x))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/fix_ct_1716_season_2025_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'batch': {k: str(v) for k, v in b.items()}, 'new_batch': new, 'photos': [list(p) for p in ph],
                       'deployment': {'id': r[0].id, 'end_date': '2025-08-18', 'end_time': '11:49', 'n_days_working': 85}}, f)
        print('old values:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
