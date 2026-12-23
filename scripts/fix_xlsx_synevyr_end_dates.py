# SPDX-License-Identifier: AGPL-3.0-only
"""
ARD Excel, tab WLCM_2023-24: swap back day and month in four Synevyr end dates
(1902, 1901, 1912 -> 06.04.2024, 1913 -> 01.03.2024) and refresh the cached
n_days result beside them. Only these cell values change; every other byte of
the sheet and every other part of the workbook is copied as is.

    venv/Scripts/python -m scripts.fix_xlsx_synevyr_end_dates FILE [--apply]
"""
import argparse
import os
import zipfile

SHEET = 'xl/worksheets/sheet9.xml'
DAYS = 'Table359[[#This Row],[end_date]]-Table359[[#This Row],[start_date]]'
# row: (old end, new end, old days, new days) as Excel serial numbers
ROWS = {85: (45447, 45388, 190, 131), 95: (45447, 45388, 172, 113), 97: (45447, 45388, 186, 127), 98: (45294, 45352, 65, 123)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    with zipfile.ZipFile(args.file) as z:
        parts = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in parts)[SHEET].decode('utf-8')
    for r, (old, new, d_old, d_new) in ROWS.items():
        for a, b in ((f'<c r="P{r}" s="211"><v>{old}</v></c>', f'<c r="P{r}" s="211"><v>{new}</v></c>'),
                     (f'<c r="R{r}" s="214"><f>{DAYS}</f><v>{d_old}</v></c>', f'<c r="R{r}" s="214"><f>{DAYS}</f><v>{d_new}</v></c>')):
            assert xml.count(a) == 1, a
            xml = xml.replace(a, b)
        print(f'P{r}: {old} -> {new}, R{r}: {d_old} -> {d_new}')
    if not args.apply:
        print('DRY RUN. Add --apply.')
        return
    tmp = args.file + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        for i, d in parts:
            z.writestr(i, xml.encode('utf-8') if i.filename == SHEET else d)
    os.replace(tmp, args.file)
    print('APPLIED')


if __name__ == '__main__':
    main()
