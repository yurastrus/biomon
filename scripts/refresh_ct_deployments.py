# SPDX-License-Identifier: AGPL-3.0-only
"""
Refresh ct_db.deployments from the ARD Excel without losing our own corrections.

Excel is read only and stays the source of the park reports and QA flags. Where the
photos prove something else, the value goes to `deployment_corrections` (one row per
deployment and field, with the Excel value it replaces) and wins over Excel at every
refresh. If Excel changes such a value later, the row is listed for a decision.

    venv/Scripts/python -m scripts.refresh_ct_deployments <ard.xlsx> [--seed] [--drop-legacy] [--apply]

--seed         first run: date differences between DB and Excel become corrections
               (the DB dates were checked against photos on 2026-12-23)
--drop-legacy  delete rows imported from the old tab 'Data 2023-2024' that repeat a
               campaign-tab deployment of the same location (their stale QC flags
               still hide data, because the worst of two overlapping rows wins)
Without --apply everything is rolled back. Old rows go to logs/. The tabs of 2021-22 and
2022-23 are skipped: their deployment_id carries the names of winter 2024-25.
Reads CT_DATABASE_URL (PROD).
"""
import argparse
import collections
import json
import os
import re
import warnings
from datetime import datetime

import pandas as pd
import sqlalchemy as sa
from dotenv import load_dotenv

from app.camera_traps.models import Deployment
from scripts.diff_deployments_excel import read_sheet

SHEETS = ('SMM_2023', 'WLCM_2023-24', 'SMM_2024', 'WLCM_2024-25', 'SMM_2025', 'WLCM_2025-26')
DATES = ('start_date', 'end_date')
TIME_OF = {'start_date': 'start_time', 'end_date': 'end_time'}
DDL = """create table if not exists deployment_corrections (
    deployment_id integer not null references deployments(id) on delete cascade,
    field varchar(60) not null,
    value text,
    excel_value text,
    reason text,
    created_at timestamp not null default now(),
    primary key (deployment_id, field))"""
# Same camera and point, other spelling in Excel (checked 2026-12-23): Excel name -> name in ct_db.
W, K, V = '2023-2024_Winter_', 'Karpatskyi NNP_', 'Verkhovynskyi NNP_'
RENAMED = {
    **{f'{W}Skolivski Beskydy NNP_0{n}': f'{W}Skolivski Beskydy NNP_{n}'
       for n in (302, 303, 304, 306, 307, 308, 309, 310, 311, 312, 313, 314, 315, 316, 317)},
    **{f'{W}{K}{a}': f'{W}{K}{b}' for a, b in (
        ('11807 (1807)', 11807), ('11808 (1812)', 11808), ('11809 (1809)', 11809), ('111810 (1810)', 11810),
        ('11812 (1808)', 11812), ('12001 (2001)', 12001), ('12003 (2003)', 12003), ('18002 (1802)', 18002), ('18006 (1806)', 18006))},
    f'{W}{V}PRK3': f'{W}{V}8', f'{W}{V}PRK2': f'{W}{V}NA', f'{W}{V}2101': f'{W}{V}2301',
    f'{W}Vyzhnytskyi NNP_2211': f'{W}Vyzhnytskyi NNP_2210', f'{W}Gorhany NR_2306': f'{W}Gorhany NR_23060',
    '2024_Summer_Hutsulshchyna NNP_1016': '2024_Summer_Hutsulshchyna NNP_10160',
    '2024_Summer_Hutsulshchyna NNP_1018': '2024_Summer_Hutsulshchyna NNP_10180',
}
# Identity in the DB stays: only dates, flags and comments follow Excel for renamed rows.
KEEP_ID = ('camera_id', 'name')
# Renamed rows whose DB dates come from the photos (Skole 303, 309, 317); the others take the Excel dates.
SEED_RENAMED = {3163, 3168, 3174}
LEGACY = re.compile(r'^(2023_Winter|2023_Summer|2024_Summer)_')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('xlsx')
    for flag in ('--seed', '--drop-legacy', '--apply'):
        ap.add_argument(flag, action='store_true')
    args = ap.parse_args()
    warnings.simplefilter('ignore')
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    columns = {c.name for c in Deployment.__table__.columns}
    xl = pd.ExcelFile(args.xlsx)
    excel, tab, renamed = {}, {}, set()
    for s in SHEETS:
        for e in read_sheet(xl, s):
            orig = e['name']
            if e['name'] == f'{W}Vyzhnytskyi NNP_2210':
                continue  # not used that winter; the DB row of this name is camera 2211
            if e['name'] in RENAMED:
                e = {k: v for k, v in e.items() if k not in KEEP_ID}
                e['name'] = RENAMED[orig]
                renamed.add(e['name'])
            assert e['name'] not in excel or tab[e['name']] == s, ('name in two tabs', e['name'])
            excel[e['name']], tab[e['name']] = e, s
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    log = {'updated': [], 'deleted': []}
    with engine.connect() as c, c.begin() as tx:
        def q(sql, **p):
            return c.execute(sa.text(sql), p)
        q("SET LOCAL lock_timeout = '10s'")
        q(DDL)
        rows = [dict(r) for r in q('select * from deployments order by id').mappings()]
        fixed = collections.defaultdict(dict)
        for r in q('select * from deployment_corrections').mappings():
            fixed[r['deployment_id']][r['field']] = r
        per_field, flips, n_seed, conflicts = collections.Counter(), collections.Counter(), 0, []
        for d in rows:
            e = excel.get(d['name'])
            if not e:
                continue
            new = {k: v for k, v in e.items() if k in columns and k != 'name'}
            if args.seed and d['location_id'] and not fixed[d['id']] and (
                    d['name'] not in renamed or d['location_id'] in SEED_RENAMED):
                for f in DATES:
                    if d[f] and e.get(f) and d[f] != e[f]:
                        for g in (f, TIME_OF[f]):
                            q("""insert into deployment_corrections (deployment_id, field, value, excel_value, reason)
                                 values (:i, :f, :v, :x, 'photos, checked 2026-12-23')""",
                              i=d['id'], f=g, v=None if d[g] is None else str(d[g]), x=None if e.get(g) is None else str(e[g]))
                            fixed[d['id']][g] = None
                            n_seed += 1
            for f, r in fixed[d['id']].items():
                if r is not None and str(e.get(f)) != str(r['excel_value']):
                    conflicts.append((d['name'], f, 'DB', r['value'], 'Excel was', r['excel_value'], 'now', e.get(f)))
                new.pop(f, None)
            if any(f in fixed[d['id']] for f in DATES):
                new.pop('n_days_working', None)
            ch = {k: v for k, v in new.items() if d[k] != v}
            if not ch:
                continue
            per_field.update(list(ch))
            if 'qc_data_not_usable' in ch:
                flips[tab[d['name']], str(d['qc_data_not_usable']), str(ch['qc_data_not_usable'])] += 1
            q('update deployments set ' + ', '.join(f'{k} = :{k}' for k in ch) + ' where id = :id', id=d['id'], **ch)
            log['updated'].append({'id': d['id'], 'name': d['name'], 'old': {k: d[k] for k in ch}, 'new': ch})
        print('in Excel tabs', len(excel), '| rows updated', len(log['updated']), '| corrections kept', n_seed or sum(map(len, fixed.values())))
        print('fields:', dict(per_field.most_common()))
        for k, n in sorted(flips.items()):
            print('  data not usable', k, n)
        for x in conflicts:
            print('  EXCEL CHANGED A CORRECTED VALUE:', *x)
        print('in Excel, not in DB:', len([n for n in excel if n not in {d['name'] for d in rows}]))
        for u in log['updated']:
            if u['name'] in renamed and {'start_date', 'end_date', 'qc_data_not_usable'} & set(u['new']):
                print('   ', u['name'], {k: f"{u['old'][k]} -> {u['new'][k]}" for k in ('start_date', 'end_date', 'qc_data_not_usable') if k in u['new']})
        if args.drop_legacy:
            own = collections.defaultdict(list)
            for d in rows:
                if d['name'] in excel and d['location_id']:
                    own[d['location_id']].append(d)
            old = [d for d in rows if d['name'] not in excel and d['location_id'] in own and LEGACY.match(d['name'])
                   and any(str(d['camera_id']).lstrip('0') == str(o['camera_id']).lstrip('0') for o in own[d['location_id']])]
            log['deleted'] = old
            q('delete from deployments where id = any(:i)', i=[d['id'] for d in old])
            print('legacy copies deleted:', len(old), dict(collections.Counter(LEGACY.match(d['name'])[1] for d in old)))
        print('after:', [tuple(r) for r in q("""select split_part(name,'_',1)||' '||split_part(name,'_',2), count(*),
            sum(coalesce(qc_data_not_usable,false)::int) from deployments where location_id is not null group by 1 order by 1""")])
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/refresh_ct_deployments_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(log, f, ensure_ascii=False, default=str)
        print('old values:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
