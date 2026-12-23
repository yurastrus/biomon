# SPDX-License-Identifier: AGPL-3.0-only
"""
Compare the ARD Excel with ct_db.deployments field by field, read only.

Uses the coercion rules of the importer and matches by deployment_id (name). Rows
corrected in ct_db on 2026-12-23 (dates) are counted apart: a plain import would
overwrite them. The legacy tab 'Data 2023-2024' is left out.

    venv/Scripts/python -m scripts.diff_deployments_excel <ard.xlsx> [--list field ...]
"""
import argparse
import collections
import os
import warnings

import pandas as pd
import sqlalchemy as sa
from dotenv import load_dotenv

from app.camera_traps import deployment_import as di


def read_sheet(xl, sheet):
    df = pd.read_excel(xl, sheet_name=sheet)
    cols = {}
    for col in df.columns:
        n = di.normalize_header(col)
        if n in di.INVERT_SOURCES:
            cols[col] = (di.INVERT_SOURCES[n], True)
        elif n in di.ALIAS_MAP and not di.ALIAS_MAP[n].startswith('__'):
            cols[col] = (di.ALIAS_MAP[n], False)
    for _i, row in df.iterrows():
        out = {}
        for col, (attr, inv) in cols.items():
            raw = row[col]
            if isinstance(raw, str) and raw.strip().upper() == 'NA':
                raw = None
            try:
                if attr in di.BOOL_FIELDS:
                    v = di.coerce_bool(raw)
                    v = (not v) if inv and v is not None else v
                elif attr == 'study_year':
                    v = di.coerce_year(raw)
                elif attr in di.INT_FIELDS:
                    v = di.coerce_int(raw)
                elif attr in di.DATE_FIELDS:
                    v = di.coerce_date(raw)
                elif attr in di.TIME_FIELDS:
                    v = di.coerce_time(raw)
                elif attr == 'camera_id':
                    v = di.coerce_camera_id(raw)
                else:
                    v = di.coerce_str(raw, 200 if attr == 'name' else None)
            except (ValueError, TypeError):
                v = None
            if v is not None:
                out[attr] = v
        gps = [pd.to_numeric(row.get(k), errors='coerce') for k in ('latitude', 'longitude')]
        out['_gps'] = not any(pd.isna(g) for g in gps)
        if out.get('name'):
            yield out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('xlsx')
    ap.add_argument('--list', nargs='*', default=[])
    args = ap.parse_args()
    warnings.simplefilter('ignore')
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c:
        c.execute(sa.text('SET TRANSACTION READ ONLY'))
        db = collections.defaultdict(list)
        for r in c.execute(sa.text('select * from deployments')).mappings():
            db[r['name']].append(r)
        locs = {r[0] for r in c.execute(sa.text('select name from locations'))}
    xl = pd.ExcelFile(args.xlsx)
    print('sheets:', xl.sheet_names)
    print('importer expects but missing:', [s for s in di.DATA_SHEETS if s not in xl.sheet_names])
    seen = set()
    for sheet in xl.sheet_names:
        if sheet == 'Data 2023-2024' or not sheet.startswith(('SMM_', 'WLCM_')):
            continue
        rows = list(read_sheet(xl, sheet))
        diff, absent, absent_loc, changed = collections.Counter(), 0, 0, 0
        for e in rows:
            seen.add(e['name'])
            d = db.get(e['name'])
            if not d:
                absent += 1
                absent_loc += e['name'] in locs
                continue
            f = [k for k, v in e.items() if k not in ('_gps', 'name') and str(d[0][k])[:100] != str(v)[:100]]
            changed += bool(f)
            diff.update(f)
            for k in f:
                if k in args.list:
                    print('   ', e['name'], k, d[0][k], '->', e[k])
        print(f'\n{sheet}: rows {len(rows)}, not in deployments {absent} (location exists {absent_loc}), different {changed}')
        print('   ', dict(diff.most_common()))
    print('\nin DB, not in these tabs:', sum(1 for n in db if n not in seen), 'names repeated in DB:', sum(1 for v in db.values() if len(v) > 1))


if __name__ == '__main__':
    main()
