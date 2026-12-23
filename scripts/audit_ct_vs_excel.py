# SPDX-License-Identifier: AGPL-3.0-only
"""
Full reconciliation of the ARD Excel with ct_db, read only.

Every Excel row, every location and every deployment falls into exactly one class
and the totals are printed, so nothing can be missing silently. Then photo-level
checks: outside deployment dates, bad dates, double uploads, series and batch
consistency. Names spelled differently in Excel come from refresh_ct_deployments.

    venv/Scripts/python -m scripts.audit_ct_vs_excel <ard.xlsx> > logs/audit.txt
Reads CT_DATABASE_URL.
"""
import argparse
import collections
import math
import os
import re
import warnings

import pandas as pd
import sqlalchemy as sa
from dotenv import load_dotenv

from scripts.refresh_ct_deployments import RENAMED, SHEETS

CAMPAIGN = {'SMM_2023': '2023_Summer', 'WLCM_2023-24': '2023-2024_Winter', 'SMM_2024': '2024_Summer',
            'WLCM_2024-25': '2024-2025_Winter', 'SMM_2025': '2025_Summer', 'WLCM_2025-26': '2025-2026_Winter'}
NOT_USED = '2023-2024_Winter_Vyzhnytskyi NNP_2210'


def txt(v):
    return '' if pd.isna(v) else str(v).strip()


def show(title, rows, limit=400):
    print(f'\n### {title}: {len(rows)}')
    for r in rows[:limit]:
        print('   ', r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('xlsx')
    args = ap.parse_args()
    warnings.simplefilter('ignore')
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c:
        c.execute(sa.text('SET TRANSACTION READ ONLY'))

        def q(sql):
            return [dict(r) for r in c.execute(sa.text(sql)).mappings()]
        locs = {r['id']: r for r in q("""select l.id, l.name, l.latitude::float lat, l.longitude::float lon, coalesce(x.n,0) n, x.f, x.t, x.bad
            from locations l left join (select o.location_id, count(*) n, min(p.captured_at)::date f, max(p.captured_at)::date t,
                count(*) filter (where p.captured_at < '2015-01-01' or p.captured_at > now()) bad
                from photos p join observations o on o.id = p.observation_id group by 1) x on x.location_id = l.id""")}
        deps = q('select id, name, location_id, start_date, end_date, camera_id, qc_data_not_usable u, qc_no_data_uploaded_by_pa nd from deployments')
        days = q("""select o.location_id l, p.captured_at::date d, count(*) n from photos p join observations o on o.id = p.observation_id group by 1, 2""")
        dup_in = q("""select o.location_id l, sum(k-1) n from (select o.location_id, p.original_filename, p.captured_at, count(*) k from photos p
            join observations o on o.id = p.observation_id where p.captured_at > '2005-01-01' group by 1,2,3 having count(*) > 1) o group by 1 order by 2 desc""")
        dup_x = q("""with a as (select distinct o.location_id l, upper(p.original_filename) f, p.captured_at t from photos p join observations o on o.id = p.observation_id
                          where p.captured_at > '2005-01-01')
            select a.l, b.l l2, count(*) n from a join a b on a.f = b.f and a.t = b.t and a.l < b.l group by 1,2 having count(*) > 2 order by 3 desc""")
        broken = q("""select 'series without photos' k, count(*) n from observations o where not exists (select 1 from photos p where p.observation_id = o.id)
            union all select 'photos without series', count(*) from photos where observation_id is null
            union all select 'series time differs from its photos', count(*) from observations o join (select observation_id, min(captured_at) a, max(captured_at) z from photos group by 1) x
                      on x.observation_id = o.id where o.series_start_time <> x.a or o.series_end_time <> x.z
            union all select 'batch belongs to another location', count(*) from photos p join observations o on o.id = p.observation_id join upload_batches b on b.id = p.upload_batch_id where b.location_id <> o.location_id
            union all select 'batches not completed', count(*) from upload_batches where status <> 'completed'
            union all select 'batches without photos', count(*) from upload_batches b where not exists (select 1 from photos p where p.upload_batch_id = b.id)
            union all select 'locations without institution', count(*) from locations l where not exists (select 1 from location_institutions i where i.location_id = l.id)""")
    by_name = {d['name']: d for d in deps}
    print('TOTALS: locations', len(locs), '| with photos', sum(l['n'] > 0 for l in locs.values()), '| photos', sum(l['n'] for l in locs.values()), '| deployments', len(deps))

    # 1. every Excel row
    xl = pd.ExcelFile(args.xlsx)
    cls, detail, used_loc, used_dep, ids = collections.Counter(), collections.defaultdict(list), {}, set(), collections.Counter()
    total = 0
    for s in SHEETS:
        df = pd.read_excel(xl, sheet_name=s)
        for i, r in df.iterrows():
            if not txt(r.get('camera_id')) and not txt(r.get('study_area_name_EN')):
                continue
            total += 1
            name = txt(r.get('deployment_id'))
            ids[s, name] += 1
            ready, up = txt(r.get('ISH_qa_dataUpload_status')).lower(), txt(r.get('IS/BD_biomon_dataUpload_status')).lower()
            d = None if name == NOT_USED else by_name.get(RENAMED.get(name, name))
            tag = f'{s} r{i + 2} {name or "(no id)"}'
            note = txt(r.get('ISH_qa_dataUpload_comment'))[:45]
            loc = locs.get(d['location_id']) if d else None
            if d:
                used_dep.add(d['id'])
            n = loc['n'] if loc else 0
            if loc:
                used_loc.setdefault(loc['id'], []).append(tag)
            is_up, is_ready = up == 'uploaded', ready.startswith('ready')
            key = ('ready' if is_ready else ready or 'no QA status', up or 'no upload status', 'photos in DB' if n else 'no photos in DB')
            cls[s, *key] += 1
            if bool(n) != is_up or (is_ready and not is_up) or (is_up and not is_ready):
                detail['status does not match the DB'].append((tag, key, 'photos', n, 'loc', loc and loc['id'], note))
            if not d and name != NOT_USED:
                detail['Excel row without deployment in DB'].append((tag, key, note))
            la, lo = (pd.to_numeric(r.get(k), errors='coerce') for k in ('latitude', 'longitude'))
            gps = not (pd.isna(la) or pd.isna(lo))
            if loc and gps and loc['lat'] is not None and loc['lon'] is not None:
                m = math.hypot((loc['lat'] - la) * 111000, (loc['lon'] - lo) * 111000 * math.cos(math.radians(la)))
                if not m < 30:
                    detail['coordinates differ by more than 30 m'].append((tag, round(m) if m == m else 'nan', 'loc', loc['id'], 'photos', n))
            if d and not loc and gps:
                detail['Excel has coordinates, DB deployment has no location'].append((tag, key, note))
            x = pd.to_numeric(r.get('n_photos'), errors='coerce')
            if n and x == x and x > 0 and (n < x * .8):
                detail['fewer photos in DB than n_photos in Excel (under 80 %)'].append((tag, 'Excel', int(x), 'DB', n, 'loc', loc['id'], txt(r.get('qc_comment'))[:70]))
    print('\nEXCEL ROWS', total, '= sum of classes', sum(cls.values()))
    for k, n in sorted(cls.items()):
        print('   ', *k, n, sep=' | ')
    show('deployment_id repeated in a tab', [(k, n) for k, n in ids.items() if n > 1])
    for k in detail:
        show(k, detail[k])

    # 2. every location
    dep_loc = collections.defaultdict(list)
    for d in deps:
        if d['location_id']:
            dep_loc[d['location_id']].append(d)
    lc, ld = collections.Counter(), collections.defaultdict(list)
    for l in locs.values():
        nm = l['name'] or ''
        camp = re.match(r'(\d{4}(?:-\d{4})?_(?:Winter|Summer))', nm)
        k = ('linked to Excel' if l['id'] in used_loc else 'campaign name, not in Excel' if camp else 'other name (not ARD)',
             'photos' if l['n'] else 'EMPTY', 'deployment' if dep_loc[l['id']] else 'no deployment')
        lc[k] += 1
        if k[0].startswith('campaign') or (not l['n'] and k[0].startswith('other')) or (l['n'] and k[2] == 'no deployment'):
            ld[k].append((l['id'], nm, 'photos', l['n'], str(l['f']), str(l['t'])))
    print('\nLOCATIONS', len(locs), '= sum of classes', sum(lc.values()))
    for k, n in sorted(lc.items()):
        print('   ', *k, n, sep=' | ')
    for k in sorted(ld):
        show('locations: ' + ' / '.join(k), ld[k])
    same = collections.defaultdict(list)
    for l in locs.values():
        m = re.match(r'(\d{4}(?:-\d{4})?_(?:Winter|Summer))', l['name'] or '')
        if m and l['lat'] and l['lon']:
            same[m[1], round(l['lat'], 4), round(l['lon'], 4)].append((l['id'], l['name'], l['n']))
    show('same campaign and same point (11 m)', [v for v in same.values() if len(v) > 1])
    show('locations without valid coordinates', [(l['id'], l['name'], l['n']) for l in locs.values() if not l['lat'] or not l['lon'] or l['lat'] != l['lat'] or l['lon'] != l['lon']])
    show('location linked to several Excel rows', [(locs[k]['name'], v) for k, v in used_loc.items() if len(v) > 1])

    # 3. every deployment
    show('deployments not in Excel', [(d['id'], d['name'], 'loc', d['location_id'], str(d['start_date']), str(d['end_date'])) for d in deps if d['id'] not in used_dep])
    show('deployment dates missing, photos exist', [(d['name'], str(d['start_date']), str(d['end_date']), locs[d['location_id']]['n'], str(locs[d['location_id']]['f']), str(locs[d['location_id']]['t']))
                                                    for d in deps if d['location_id'] and locs[d['location_id']]['n'] and not (d['start_date'] and d['end_date'])])
    show('deployment ends before it starts', [(d['name'], str(d['start_date']), str(d['end_date'])) for d in deps if d['start_date'] and d['end_date'] and d['end_date'] < d['start_date']])
    show('several deployments at one location', [(locs[k]['name'], [(d['name'], str(d['start_date']), str(d['end_date'])) for d in v]) for k, v in dep_loc.items() if len(v) > 1])
    show('photos exist, deployment says "no data uploaded"', [(d['name'], locs[d['location_id']]['n']) for d in deps if d['location_id'] and d['nd'] and locs[d['location_id']]['n']])

    # 4. photos
    out = collections.defaultdict(lambda: [0, None, None])
    for r in days:
        ds = [d for d in dep_loc[r['l']] if d['start_date']]
        if ds and not any(d['start_date'] <= r['d'] <= (d['end_date'] or r['d']) for d in ds):
            o = out[r['l']]
            o[0] += r['n']
            o[1], o[2] = min(o[1] or r['d'], r['d']), max(o[2] or r['d'], r['d'])
    show('photos outside deployment dates', sorted(((v[0], 'of', locs[k]['n'], k, locs[k]['name'], str(v[1]), str(v[2]), 'dep', [(str(d['start_date']), str(d['end_date'])) for d in dep_loc[k]]) for k, v in out.items()), reverse=True, key=lambda x: x[0]))
    show('photos before 2015 or in the future', [(l['id'], l['name'], l['bad'], 'of', l['n']) for l in locs.values() if l['bad']])
    show('same name and second twice inside a location', [(r['n'], r['l'], locs[r['l']]['name'], 'of', locs[r['l']]['n']) for r in dup_in])
    show('same name and second in two locations (3 and more)', [(r['n'], locs[r['l']]['name'], '<->', locs[r['l2']]['name'], r['l'], r['l2']) for r in dup_x])
    show('consistency', [(r['k'], r['n']) for r in broken])


if __name__ == '__main__':
    main()
