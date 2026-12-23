# SPDX-License-Identifier: AGPL-3.0-only
"""
ARD Excel: put back the five end dates changed on 2026-12-23 (user decision: only
upload status cells may be edited there). The end_date and day count cells of
these rows are copied byte for byte from the copies made before the edits; the
rest of the workbook is kept as is. The dates in ct_db are not touched.

    venv/Scripts/python -m scripts.revert_xlsx_end_dates FILE [--apply]
"""
import argparse
import os
import re
import zipfile

SOURCES = (('SMM_2025', 'logs/ard_before_1716_enddate_20261223.xlsx', (49,)),
           ('WLCM_2023-24', 'logs/ard_before_synevyr_dates_20261223.xlsx', (85, 95, 97, 98)))


def part_of(z, sheet):
    rid = re.search(rf'<sheet [^>]*name="{re.escape(sheet)}"[^>]*r:id="(\w+)"', z.read('xl/workbook.xml').decode())[1]
    rel = next(m for m in re.findall(r'<Relationship [^>]*>', z.read('xl/_rels/workbook.xml.rels').decode()) if f'Id="{rid}"' in m)
    return 'xl/' + re.search(r'Target="([^"]+)"', rel)[1].lstrip('/').removeprefix('xl/')


def cells(xml, row):
    body = re.search(rf'<row [^>]*\br="{row}"[^>]*>.*?</row>', xml, re.S)[0]
    return dict((m[1], m[0]) for m in re.finditer(r'<c r="([A-Z]+)\d+"[^>]*?(?:/>|>.*?</c>)', body, re.S))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    with zipfile.ZipFile(args.file) as z:
        parts = [(i, z.read(i.filename)) for i in z.infolist()]
        new = {}
        for sheet, src, rows in SOURCES:
            part = part_of(z, sheet)
            xml = z.read(part).decode('utf-8')
            with zipfile.ZipFile(src) as s:
                old = s.read(part_of(s, sheet)).decode('utf-8')
            for row in rows:
                a, b = cells(xml, row), cells(old, row)
                diff = [k for k in a if a[k] != b.get(k)]
                dates = [k for k in diff if k in ('P', 'R')]
                print(sheet, row, 'differs in', diff, *(f'\n   {a[k]} -> {b[k]}' for k in dates))
                assert 'P' in dates
                for k in dates:
                    assert xml.count(a[k]) == 1
                    xml = xml.replace(a[k], b[k])
            new[part] = xml.encode('utf-8')
    if not args.apply:
        print('DRY RUN. Add --apply.')
        return
    tmp = args.file + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        for i, d in parts:
            z.writestr(i, new.get(i.filename, d))
    os.replace(tmp, args.file)
    print('APPLIED')


if __name__ == '__main__':
    main()
