# SPDX-License-Identifier: AGPL-3.0-only
"""
DONE ONCE on 2026-12-23, DO NOT RERUN with --apply: ct_db now holds better dates than Excel (see WORKLOG).

Copy corrected deployment dates from the ARD Excel into ct_db.deployments.

The DB was filled from the park reports; later the QA person corrected many dates
in Excel after looking at control and installation photos. A row is applied only
if both Excel dates are present and in order, and the Excel interval holds at
least as many photos of the location as the DB interval does; otherwise it is
listed as "left". A second (legacy) deployment of the same location is updated
too when it carries the same old dates, because effort is the union of all
deployments. Start/end times follow Excel only where that side's date changes
and Excel has a time.

    venv/Scripts/python -m scripts.sync_ct_deployment_dates <ard.xlsx> [--apply]
Old values go to logs/sync_ct_deployment_dates_<stamp>.json. Reads CT_DATABASE_URL (PROD).
"""
import argparse
import collections
import json
import os
import re
import warnings
from datetime import datetime, time

import openpyxl
import sqlalchemy as sa
from dotenv import load_dotenv

TABS = ('WLCM_2023-24', 'SMM_2024', 'WLCM_2024-25', 'SMM_2025')


def norm(name):
    s = re.sub(r'\s*\(.*?\)', '', str(name or '').strip().lower())
    s = re.sub(r'[\s_]+', ' ', s)
    m = re.match(r'(.*?)(\d+)$', s)
    return f"{m[1].strip()} {m[2].lstrip('0')}" if m else s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('xlsx')
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    warnings.simplefilter('ignore')
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    wb = openpyxl.load_workbook(args.xlsx, read_only=True, data_only=True)
    with engine.connect() as c, c.begin() as tx:
        c.execute(sa.text("SET LOCAL lock_timeout = '10s'"))
        by_name, by_loc = collections.defaultdict(list), collections.defaultdict(list)
        for d in c.execute(sa.text("""select id, name, location_id, start_date, end_date, start_time, end_time, n_days_working
                                        from deployments where location_id is not null""")):
            by_name[norm(d.name)].append(d)
            by_loc[d.location_id].append(d)
        days = collections.defaultdict(dict)
        for loc, day, n in c.execute(sa.text("""select o.location_id, (p.captured_at at time zone 'UTC')::date, count(*)
                from photos p join observations o on o.id = p.observation_id group by 1, 2""")):
            days[loc][day] = n

        def inside(loc, a, b):
            return sum(n for d, n in days[loc].items() if (a is None or d >= a) and (b is None or d <= b))

        old, left, other = [], [], []
        for tab in TABS:
            rows = list(wb[tab].iter_rows(values_only=True))
            head = [str(h) for h in rows[0]]
            for r in rows[1:]:
                x = dict(zip(head, r))
                a, b = (v.date() if isinstance(v, datetime) else None for v in (x.get('start_date'), x.get('end_date')))
                for d in by_name.get(norm(x.get('deployment_id')), []):
                    if (a, b) == (d.start_date, d.end_date):
                        continue
                    loc = d.location_id
                    if not a or not b or a > b or inside(loc, a, b) < inside(loc, d.start_date, d.end_date):
                        left.append((d.name, str(d.start_date), str(d.end_date), str(a), str(b), len(days[loc]) and inside(loc, None, None)))
                        continue
                    nd = x.get('n_days_working')
                    nd = int(nd) if isinstance(nd, (int, float)) and abs(nd - (b - a).days) <= 1 else (b - a).days
                    for t in by_loc[loc]:
                        if (t.start_date, t.end_date) != (d.start_date, d.end_date):
                            other.append((t.name, str(t.start_date), str(t.end_date), 'next to', d.name, str(a), str(b)))
                            continue
                        st = x['start_time'] if a != t.start_date and isinstance(x.get('start_time'), time) else t.start_time
                        et = x['end_time'] if b != t.end_date and isinstance(x.get('end_time'), time) else t.end_time
                        c.execute(sa.text("""update deployments set start_date = :a, end_date = :b, start_time = :st,
                                                    end_time = :et, n_days_working = :n where id = :i"""),
                                  {'a': a, 'b': b, 'st': st, 'et': et, 'n': nd, 'i': t.id})
                        old.append({'id': t.id, 'location_id': loc, 'name': t.name, 'old': [str(t.start_date), str(t.end_date), str(t.start_time), str(t.end_time), t.n_days_working],
                                    'new': [str(a), str(b), str(st), str(et), nd],
                                    'photos_in': [inside(loc, t.start_date, t.end_date), inside(loc, a, b), inside(loc, None, None)]})
        for o in old:
            print(o['id'], o['location_id'], o['name'], o['old'], '->', o['new'], 'photos in old/new/all', o['photos_in'])
        print('UPDATED deployments', len(old), 'locations', len({o['location_id'] for o in old}))
        print('LEFT', len(left), *left, sep='\n  ')
        print('OTHER DEPLOYMENT WITH OTHER DATES', len(other), *other, sep='\n  ')
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/sync_ct_deployment_dates_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(old, f, ensure_ascii=False, indent=1)
        print('old values:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
