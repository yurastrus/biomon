# SPDX-License-Identifier: AGPL-3.0-only
"""
Cheremoskyi NNP 1607 winter 2023-24 (loc 3124, deployment 171): the DB row held
the dates of summer 2023 (18.07-24.10.2023). Set them to the ARD Excel values
(WLCM_2023-24 row 27: 22.11.2023-09.04.2024, 139 days). Only
dates are changed; start/end times and n_photos (131) stay, although both look
copied from summer 2023 in the DB and in Excel alike.

    venv/Scripts/python -m scripts.fix_ct_1607_dates [--apply]
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import os

import sqlalchemy as sa
from dotenv import load_dotenv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c, c.begin() as tx:
        c.execute(sa.text("SET LOCAL lock_timeout = '10s'"))
        r = c.execute(sa.text("""update deployments set start_date = '2023-11-22',
            end_date = '2024-04-09', n_days_working = 139
            where id = 171 and location_id = 3124 and start_date = '2023-07-18' and end_date = '2023-10-24'
            returning start_date::text, end_date::text, n_days_working, n_days_calc""")).all()
        assert len(r) == 1, r
        print(tuple(r[0]))
        print('photos inside / all:', tuple(c.execute(sa.text("""select count(*) filter (where captured_at::date between
            d.start_date and d.end_date), count(*) from photos p join observations o on o.id = p.observation_id
            join deployments d on d.id = 171 where o.location_id = 3124""")).one()))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
    print('APPLIED')


if __name__ == '__main__':
    main()
