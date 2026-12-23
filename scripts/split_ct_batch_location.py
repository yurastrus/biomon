# SPDX-License-Identifier: AGPL-3.0-only
"""
Split one uploaded CT batch that mixes two cameras (2026-12-22).

Uzhanskyi summer 2025: the park delivered cameras 2007 and 2008 in one folder,
uploaded as 2007 (loc 2950). Files `I__*` are 2007's own (stamp 2007), all the
rest are 2008's (stamp 2008). This moves the 2008 series to loc 1527 in a new
batch and corrects both clocks. Series, identifications and AI predictions
keep their ids. system_filename is NOT renamed (files are served by photo id).
captured_at - upload_batches.time_offset_seconds stays the camera time.

    venv/Scripts/python -m scripts.split_ct_batch_location            # dry run
    venv/Scripts/python -m scripts.split_ct_batch_location --apply
Old values go to logs/split_ct_batch_<stamp>.json. Reads CT_DATABASE_URL (PROD).
"""
import argparse
import json
import os
import uuid
from datetime import datetime

import sqlalchemy as sa
from dotenv import load_dotenv

BATCH = 'ba0e84b5-1768-40d2-95b0-219ecc3faa93'
SRC, DST = 2950, 1527
SRC_OFFSET, DST_OFFSET = -43200, -36600      # 2007: AM/PM; 2008: camera 22:17 = phone 12:07
EXPECT_SRC, EXPECT_DST = 11, 357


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
        b = dict(q("select * from upload_batches where id = :b for update", b=BATCH).mappings().one())
        assert b['location_id'] == SRC and b['time_offset_seconds'] == 0, 'already processed'
        ph = q("""select p.id, p.original_filename f, p.captured_at::text t, p.observation_id o
                    from photos p where p.upload_batch_id = :b""", b=BATCH).all()
        own = [p for p in ph if p.f.startswith('I__')]
        mov = [p for p in ph if not p.f.startswith('I__')]
        so, sm = sorted({p.o for p in own}), sorted({p.o for p in mov})
        assert (len(own), len(mov)) == (EXPECT_SRC, EXPECT_DST) and not set(so) & set(sm)
        assert q("select count(*) from observations where location_id = :d", d=DST).scalar() == 0
        assert q("select count(*) from observations where id = any(:o) and location_id <> :s", o=so + sm, s=SRC).scalar() == 0
        assert q("select count(*) from photos where observation_id = any(:o) and upload_batch_id <> :b", o=so + sm, b=BATCH).scalar() == 0
        obs = q("""select id, series_start_time::text a, series_end_time::text z, status
                     from observations where id = any(:o)""", o=so + sm).all()
        new = str(uuid.uuid4())
        cols = [k for k in b]
        nb = dict(b, id=new, location_id=DST, total_files=len(mov), processed_files=len(mov),
                  time_offset_seconds=DST_OFFSET)
        q(f"insert into upload_batches ({', '.join(cols)}) values ({', '.join(':' + k for k in cols)})", **nb)
        q("""update upload_batches set total_files = :n, processed_files = :n, time_offset_seconds = :s
              where id = :b""", n=len(own), s=SRC_OFFSET, b=BATCH)
        n = {}
        n['photos_moved'] = q("""update photos set upload_batch_id = :n, captured_at = captured_at + make_interval(secs => :s)
                                  where id = any(:i)""", n=new, s=DST_OFFSET, i=[p.id for p in mov]).rowcount
        n['photos_own'] = q("update photos set captured_at = captured_at + make_interval(secs => :s) where id = any(:i)",
                            s=SRC_OFFSET, i=[p.id for p in own]).rowcount
        for key, ids, loc, s in (('series_moved', sm, DST, DST_OFFSET), ('series_own', so, SRC, SRC_OFFSET)):
            n[key] = q("""update observations set location_id = :l,
                             series_start_time = series_start_time + make_interval(secs => :s),
                             series_end_time = series_end_time + make_interval(secs => :s)
                           where id = any(:o)""", l=loc, s=s, o=ids).rowcount
        for loc in (SRC, DST):
            q("""update locations set photo_count = (select count(*) from photos p
                    join observations o on o.id = p.observation_id
                   where o.location_id = :l and p.status in ('pending','completed','needs_review')) where id = :l""", l=loc)
        print(n, 'new batch', new)
        for r in q("""select o.location_id, count(p.id), count(distinct o.id), min(p.captured_at)::text, max(p.captured_at)::text,
                             (select count(*) from identifications i join photos x on x.id = i.photo_id
                                join observations y on y.id = x.observation_id where y.location_id = o.location_id) idents,
                             bool_and(p.captured_at between o.series_start_time and o.series_end_time) inside
                        from observations o join photos p on p.observation_id = o.id
                       where o.location_id in (:s, :d) group by 1""", s=SRC, d=DST):
            print(tuple(r))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/split_ct_batch_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'batch': {k: str(v) for k, v in b.items()}, 'new_batch': new,
                       'photos': [list(p) for p in ph], 'observations': [list(o) for o in obs]}, f)
        print('old values:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
