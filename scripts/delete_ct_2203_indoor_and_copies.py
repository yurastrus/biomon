# SPDX-License-Identifier: AGPL-3.0-only
"""
Delete from ct_db, approved by the user on 2026-12-23. DATABASE ROWS ONLY, no
photo file is touched anywhere.

1. 935 frames of Vyzhnytskyi 2203 summer 2024 (loc 235) before 21.08.2024, the
   installation day: the camera was running inside a house and a car (people).
2. 18 stray copies whose twin (same file name and second) stays in its own
   location: 12 of Hutsulshchyna 10160 (loc 147) in 10180 (loc 135) and 6 of
   KBR 17280 (loc 1388) in 17250 (loc 1386). The second is the one at which the
   owner camera takes its daily control frame.

    venv/Scripts/python -m scripts.delete_ct_2203_indoor_and_copies [--apply]
Full copies of all deleted rows go to logs/deleted_ct_2203_and_copies_<stamp>.json.
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import json
import os
from datetime import datetime

import sqlalchemy as sa
from dotenv import load_dotenv

from scripts.remove_duplicate_ct_data import delete_observations

COPIES = ((135, 147, 12), (1386, 1388, 6))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c, c.begin() as tx:
        def q(sql, **p):
            return c.execute(sa.text(sql), p)
        q("SET LOCAL lock_timeout = '10s'")
        groups = [(235, 935, [r[0] for r in q("""select o.id from observations o join photos p on p.observation_id = o.id
            where o.location_id = 235 group by o.id having max(p.captured_at) < '2024-08-21'""")])]
        for loc, own, n in COPIES:
            groups.append((loc, n, [r[0] for r in q("""select o.id from observations o join photos p on p.observation_id = o.id
                where o.location_id = :l group by o.id
                having bool_and(exists (select 1 from photos x join observations y on y.id = x.observation_id
                       where y.location_id = :w and x.original_filename = p.original_filename and x.captured_at = p.captured_at))""",
                l=loc, w=own)]))
        obs = [i for g in groups for i in g[2]]
        batches = {}
        for loc, n, ids in groups:
            got = q("select upload_batch_id b, count(*) k from photos where observation_id = any(:o) group by 1", o=ids).all()
            assert sum(r.k for r in got) == n, (loc, n, got)
            for r in got:
                batches[r.b] = batches.get(r.b, 0) + r.k
        ph = "select id from photos where observation_id = any(:o)"
        dump = {}
        for t, w in (('observations', 'id = any(:o)'), ('photos', 'observation_id = any(:o)'),
                     ('identifications', f'photo_id in ({ph})'),
                     ('identification_behaviors', f'identification_id in (select id from identifications where photo_id in ({ph}))'),
                     ('ai_predictions', f'observation_id = any(:o) or photo_id in ({ph})')):
            dump[t] = [r[0] for r in q(f'select to_jsonb(x) from {t} x where {w}', o=obs)]
        n, _files = delete_observations(c, obs)
        assert n['photos'] == 953 == len(dump['photos']) and n['observations'] == len(obs) == len(dump['observations'])
        for b, k in batches.items():
            q('update upload_batches set total_files = total_files - :n, processed_files = processed_files - :n where id = :b', n=k, b=b)
        print(n)
        for loc, _n, _ids in groups:
            q("""update locations set photo_count = (select count(*) from photos p join observations o on o.id = p.observation_id
                  where o.location_id = :l and p.status in ('pending','completed','needs_review')) where id = :l""", l=loc)
            print(loc, tuple(q("""select count(*), count(distinct o.id), min(captured_at)::text, max(captured_at)::text
                from photos p join observations o on o.id = p.observation_id where o.location_id = :l""", l=loc).one()))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/deleted_ct_2203_and_copies_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dump, f, ensure_ascii=False, default=str)
        print('deleted rows saved:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
