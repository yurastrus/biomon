# SPDX-License-Identifier: AGPL-3.0-only
"""
Delete 363 stray copies from ct_db, approved by the user on 2026-12-23:
  Synohora 2613 summer 2025 (1555): 266 lapse frames of 2612 winter (1459) and 2604 (1546)
  Synohora 2610 summer 2025 (1552): 90 lapse frames of 2602 (89) and 2611 (1553)
  "name_.JPG" next to "name.JPG": Synohora 2606 (219) 3, Synevyr 1906 (168) 3, 1902 (129) 1
A photo is deleted only if its original (same file name and camera time) exists.
DATABASE ROWS ONLY: no photo file, location or deployment is touched.

    venv/Scripts/python -m scripts.delete_ct_stray_copies [--apply]
Copies of all deleted rows go to logs/deleted_ct_stray_copies_<stamp>.json.
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import json
import os
from datetime import datetime

import sqlalchemy as sa
from dotenv import load_dotenv

FOREIGN = ((1555, [1459, 1546], 266), (1552, [89, 1553], 90))
SUFFIXED = ((219, 3), (168, 3), (129, 1))
PHOTOS = """select p.id, p.observation_id, upper(p.original_filename) f, o.location_id l,
                   p.captured_at - make_interval(secs => coalesce(b.time_offset_seconds, 0)) cam_time
              from photos p join observations o on o.id = p.observation_id
              left join upload_batches b on b.id = p.upload_batch_id where o.location_id = any(:l)"""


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
        ids, touched = [], []
        for loc, owners, n in FOREIGN:
            orig = {(r.f, r.cam_time) for r in q(PHOTOS, l=owners)}
            hit = [r.id for r in q(PHOTOS, l=[loc]) if r.f.startswith('L') and (r.f, r.cam_time) in orig]
            assert len(hit) == n, (loc, len(hit))
            ids += hit
            touched.append(loc)
        for loc, n in SUFFIXED:
            rows = q(PHOTOS, l=[loc]).all()
            have = {(r.f, r.cam_time) for r in rows}
            hit = [r.id for r in rows if r.f.endswith('_.JPG') and (r.f[:-5] + '.JPG', r.cam_time) in have]
            assert len(hit) == n, (loc, len(hit))
            ids += hit
            touched.append(loc)
        assert len(set(ids)) == 363
        assert not q('select count(*) from photos where id = any(:i) and is_favorite', i=ids).scalar()
        obs = [r[0] for r in q('select distinct observation_id from photos where id = any(:i)', i=ids)]
        gone = [r[0] for r in q("""select o.id from observations o where o.id = any(:o) and not exists (
            select 1 from photos p where p.observation_id = o.id and p.id <> all(:i))""", o=obs, i=ids)]
        dump = {}
        for t, w in (('observations', 'id = any(:o)'), ('photos', 'id = any(:i)'), ('identifications', 'photo_id = any(:i)'),
                     ('identification_behaviors', 'identification_id in (select id from identifications where photo_id = any(:i))'),
                     ('ai_predictions', 'photo_id = any(:i) or observation_id = any(:g)')):
            k = {'o': obs, 'i': ids, 'g': gone}
            dump[t] = [r[0] for r in c.execute(sa.text(f'select to_jsonb(x) from {t} x where {w}'),
                                               {a: v for a, v in k.items() if f':{a})' in w})]
        batches = {r[0]: r[1] for r in q('select upload_batch_id::text, count(*) from photos where id = any(:i) and upload_batch_id is not null group by 1', i=ids)}
        n = {'ai': q('delete from ai_predictions where photo_id = any(:i) or observation_id = any(:g)', i=ids, g=gone).rowcount}
        n['behaviors'] = q('delete from identification_behaviors where identification_id in (select id from identifications where photo_id = any(:i))', i=ids).rowcount
        n['identifications'] = q('delete from identifications where photo_id = any(:i)', i=ids).rowcount
        n['photos'] = q('delete from photos where id = any(:i)', i=ids).rowcount
        n['observations'] = q('delete from observations where id = any(:g)', g=gone).rowcount
        n['series_shrunk'] = q("""update observations o set photo_count = x.n, series_start_time = x.a, series_end_time = x.b
            from (select observation_id, count(*) n, min(captured_at) a, max(captured_at) b from photos where observation_id = any(:o) group by 1) x
            where x.observation_id = o.id""", o=obs).rowcount
        for b, k in batches.items():
            q('update upload_batches set total_files = greatest(total_files - :k, 0), processed_files = greatest(processed_files - :k, 0) where id = :b', k=k, b=b)
        # the stored counter may never exceed the photos that are really there
        q("""update locations l set photo_count = least(l.photo_count, (select count(*) from photos p
               join observations o on o.id = p.observation_id where o.location_id = l.id)) where l.id = any(:l)""", l=touched)
        assert n['photos'] == 363
        print(n)
        for r in q("""select l.id, l.name, l.photo_count, count(p.id) photos, count(distinct o.id) series, min(p.captured_at)::date::text, max(p.captured_at)::date::text
                        from locations l left join observations o on o.location_id = l.id left join photos p on p.observation_id = o.id
                       where l.id = any(:l) group by 1 order by 1""", l=touched + [1459, 1546, 89, 1553]):
            print(tuple(r))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/deleted_ct_stray_copies_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dump, f, ensure_ascii=False, default=str)
        print('deleted rows saved:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
