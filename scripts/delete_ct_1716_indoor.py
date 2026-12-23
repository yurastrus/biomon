# SPDX-License-Identifier: AGPL-3.0-only
"""
Delete from ct_db the 217 indoor frames of KBR 1716 (loc 1501, batch f0dc08fc,
07-28.09.2025): the camera was off the tree but still running. Approved by the
user on 2026-12-23. DATABASE ROWS ONLY: no photo file is touched anywhere.

    venv/Scripts/python -m scripts.delete_ct_1716_indoor [--apply]
Full copies of all deleted rows go to logs/deleted_ct_1716_indoor_<stamp>.json.
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import json
import os
from datetime import datetime

import sqlalchemy as sa
from dotenv import load_dotenv

from scripts.remove_duplicate_ct_data import delete_observations

LOC, BATCH, N, SERIES = 1501, 'f0dc08fc-fae8-493a-b247-211b9251c095', 217, 75


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c, c.begin() as tx:
        c.execute(sa.text("SET LOCAL lock_timeout = '10s'"))
        obs = [r[0] for r in c.execute(sa.text("""select distinct observation_id from photos
            where upload_batch_id = :b and captured_at >= '2025-09-07' and captured_at < '2025-09-29'"""), {'b': BATCH})]
        ph = "select id from photos where observation_id = any(:o)"
        dump = {}
        for t, w in (('observations', 'id = any(:o)'), ('photos', 'observation_id = any(:o)'),
                     ('identifications', f'photo_id in ({ph})'),
                     ('identification_behaviors', f'identification_id in (select id from identifications where photo_id in ({ph}))'),
                     ('ai_predictions', f'observation_id = any(:o) or photo_id in ({ph})')):
            dump[t] = [r[0] for r in c.execute(sa.text(f'select to_jsonb(x) from {t} x where {w}'), {'o': obs})]
        assert len(obs) == SERIES and len(dump['photos']) == N
        assert all(o['location_id'] == LOC for o in dump['observations'])
        n, _files = delete_observations(c, obs)
        assert n['photos'] == N and n['observations'] == SERIES
        c.execute(sa.text('update upload_batches set total_files = total_files - :n, processed_files = processed_files - :n where id = :b'), {'n': N, 'b': BATCH})
        c.execute(sa.text('update locations set photo_count = photo_count - :n where id = :l'), {'n': N, 'l': LOC})
        print(n)
        print(tuple(c.execute(sa.text("""select count(*), count(distinct o.id), min(captured_at)::text, max(captured_at)::text,
            (select photo_count from locations where id = :l), (select total_files from upload_batches where id = :b)
            from photos p join observations o on o.id = p.observation_id where o.location_id = :l"""), {'l': LOC, 'b': BATCH}).one()))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/deleted_ct_1716_indoor_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dump, f, ensure_ascii=False, default=str)
        print('deleted rows saved:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
