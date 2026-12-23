# SPDX-License-Identifier: AGPL-3.0-only
"""
Delete from ct_db the 87 copies of KBR 1702 winter 2024-25 (loc 1370) that sit
in KBR 1711 (loc 1376). The 1702 camera carried id 1711 in its settings, so its
card was uploaded under both. Every copy matches the 1702 photo by file name and
time, and has the same species votes. Requested by the user on 2026-12-23.
DATABASE ROWS ONLY: no photo file is touched.

    venv/Scripts/python -m scripts.delete_ct_1711_copies [--apply]
Copies of all deleted rows go to logs/deleted_ct_1711_copies_<stamp>.json.
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import json
import os
from datetime import datetime

import sqlalchemy as sa
from dotenv import load_dotenv

from scripts.remove_duplicate_ct_data import delete_observations

LOC, KEEP, BATCH, N = 1376, 1370, '7850f535-4249-4188-84f7-5cb1af426bb2', 87


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c, c.begin() as tx:
        c.execute(sa.text("SET LOCAL lock_timeout = '10s'"))
        # only series in which EVERY photo has its original at KEEP
        obs = [r[0] for r in c.execute(sa.text("""select o.id from observations o join photos p on p.observation_id = o.id
            where o.location_id = :l and p.upload_batch_id = :b group by o.id
            having bool_and(exists(select 1 from photos q join observations z on z.id = q.observation_id
                where z.location_id = :k and q.captured_at = p.captured_at and q.original_filename = p.original_filename))"""),
            {'l': LOC, 'b': BATCH, 'k': KEEP})]
        ph = "select id from photos where observation_id = any(:o)"
        dump = {}
        for t, w in (('observations', 'id = any(:o)'), ('photos', 'observation_id = any(:o)'),
                     ('identifications', f'photo_id in ({ph})'),
                     ('identification_behaviors', f'identification_id in (select id from identifications where photo_id in ({ph}))'),
                     ('ai_predictions', f'observation_id = any(:o) or photo_id in ({ph})')):
            dump[t] = [r[0] for r in c.execute(sa.text(f'select to_jsonb(x) from {t} x where {w}'), {'o': obs})]
        assert len(dump['photos']) == N, len(dump['photos'])
        n, _files = delete_observations(c, obs)
        assert n['photos'] == N
        c.execute(sa.text('update upload_batches set total_files = total_files - :n, processed_files = processed_files - :n where id = :b'), {'n': N, 'b': BATCH})
        c.execute(sa.text('update locations set photo_count = photo_count - :n where id = :l'), {'n': N, 'l': LOC})
        print(n)
        for r in c.execute(sa.text("""select o.location_id, count(*), count(distinct o.id), min(captured_at)::text, max(captured_at)::text,
            (select photo_count from locations l where l.id = o.location_id)
            from photos p join observations o on o.id = p.observation_id where o.location_id in (:l, :k) group by 1"""), {'l': LOC, 'k': KEEP}):
            print(tuple(r))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/deleted_ct_1711_copies_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dump, f, ensure_ascii=False, default=str)
        print('deleted rows saved:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
