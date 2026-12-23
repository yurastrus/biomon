# SPDX-License-Identifier: AGPL-3.0-only
"""
Synevyr NNP winter 2023-24: end dates with day and month swapped. 1901, 1902,
1912 (04.06.2024 -> 06.04.2024) and 1913 (03.01.2024 -> 01.03.2024). In all four
the last photo is on exactly the swapped date. Both deployment rows of each
location are changed. The ARD Excel was fixed by fix_xlsx_synevyr_end_dates.

    venv/Scripts/python -m scripts.fix_ct_synevyr_end_dates [--apply]
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import os

import sqlalchemy as sa
from dotenv import load_dotenv

FIX = {130: ('2024-06-04', '2024-04-06'), 129: ('2024-06-04', '2024-04-06'),
       169: ('2024-06-04', '2024-04-06'), 170: ('2024-01-03', '2024-03-01')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c, c.begin() as tx:
        c.execute(sa.text("SET LOCAL lock_timeout = '10s'"))
        for loc, (bad, good) in FIX.items():
            last = c.execute(sa.text("""select max(p.captured_at at time zone 'UTC')::date::text from photos p
                join observations o on o.id = p.observation_id where o.location_id = :l"""), {'l': loc}).scalar()
            assert last == good, (loc, last)
            r = c.execute(sa.text("""update deployments set end_date = cast(:g as date), n_days_working = cast(:g as date) - start_date
                where location_id = :l and end_date = cast(:b as date) returning id, name, start_date::text, end_date::text, n_days_working"""),
                {'g': good, 'b': bad, 'l': loc}).all()
            assert len(r) == 2, (loc, r)
            print(*map(tuple, r), sep='\n')
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
    print('APPLIED')


if __name__ == '__main__':
    main()
