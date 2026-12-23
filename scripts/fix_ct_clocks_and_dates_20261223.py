# SPDX-License-Identifier: AGPL-3.0-only
"""
Camera clocks that were wrong for a whole deployment (mostly AM/PM, 12 h) and
deployment dates that contradict the photos.

Evidence for CLOCK rows: people (staff) in the installation and removal series at
night by the camera clock and at midday after the shift; the same shift against
the Excel start and end times; day/night of the frames themselves (infrared or
dark against colour) compared with the sun elevation at the location.
SIGN_BY_START rows: the 12 h are certain, the sign is not (each sign fits one end
of the deployment); the installation date of the record was kept, so the calendar
date of these photos may be off by one day, the time of day is not.

Evidence for DATES rows: the installation or removal photo (or the last lapse)
matches the Excel time to the minute on another date (day and month swapped,
off by one or two days), or the camera demonstrably worked longer.

    venv/Scripts/python -m scripts.fix_ct_clocks_and_dates_20261223 [--apply]
Old values go to logs/. Reads CT_DATABASE_URL (PROD).
"""
import argparse
import json
import os
from datetime import datetime

import sqlalchemy as sa
from dotenv import load_dotenv

H = 3600
D = 86400
# location: (shift in seconds, new start date or None, new end date or None)
CLOCK = {
    105: (12 * H, None, None), 118: (12 * H, None, None),                      # Cheremoskyi 1606, 1608 summer 2023
    236: (12 * H, None, '2024-10-08'), 237: (12 * H, None, '2024-10-08'),      # Cheremoskyi 1601, 1608 summer 2024
    241: (12 * H, None, '2024-10-17'), 239: (12 * H, None, None),              # Cheremoskyi 1604, 1606 summer 2024
    1366: (12 * H, None, None),                                                # Cheremoskyi 1606 winter 2024-25
    137: (-12 * H, None, None), 254: (-36744, None, None),                     # Gorhany 2301 winter 2023-24, summer 2024
    243: (54 * D + 240, None, None), 255: (8 * D + 12 * H + 2040, None, None),  # Gorhany 2302, 2304 summer 2024
    1540: (12 * H, None, None),                                                # Gorhany 2302 summer 2025
    146: (12 * H, None, None), 1354: (12 * H, None, None),                     # Hutsulshchyna 1012 w23-24, 1015 w24-25
    250: (24 * D + 600, None, None),                                           # Hutsulshchyna 1001 summer 2024
    164: (12 * H, None, None), 94: (-12 * H, None, None),                      # Karpatskyi BR 1703 w23-24, 1711 s25
    259: (-12 * H, '2024-09-10', None),                                        # Karpatskyi BR 17250 summer 2024
    177: (12 * H, None, None), 219: (12 * H, None, None),                      # Synohora 2602 w23-24, 2606 s24
    227: (-12 * H, None, '2024-09-18'), 233: (12 * H, None, None),             # Synohora 2602, 2613 summer 2024
    1448: (-12 * H, None, None), 1453: (-12 * H, None, None),                  # Synohora 2601, 2606 winter 2024-25
    1460: (-12 * H, None, None),                                               # Synohora 2613 winter 2024-25
    89: (-12 * H, None, None), 1546: (11 * H, None, None),                     # Synohora 2602, 2604 summer 2025
    1417: (-12 * H, None, None), 1420: (-12 * H, None, None),                  # Uzhanskyi 2003, 2008 winter 2024-25
    3215: (-12 * H, '2024-06-12', '2024-10-23'),                               # Uzhanskyi 2003 summer 2024
    46: (-12 * H, None, None), 60: (-12 * H, None, None),                      # Skolivski 0310 s24, 0315 s25
    1619: (39300, None, None), 1620: (12 * H, None, None),                     # Drevlianskyi 0420, Nobelskyi 0910 s25
    2940: (12 * H, None, None), 1475: (2 * H, None, None),                     # KNNP 1817, Zacharovanyi Krai 11110 s25
    1586: (30 * D, None, None),                                                # Chornobyl 0128 s25 (06 set instead of 07)
    1520: (12 * H, None, None), 3254: (12 * H, None, None),                    # Synevyr 1911 summer 2025, winter 2024-25
}
SIGN_BY_START = {
    2960: (-12 * H, None, '2024-04-09'), 2961: (-12 * H, None, '2024-04-09'),  # Cheremoskyi 1604, 1601 winter 2023-24
    1555: (12 * H, None, '2025-10-15'),                                        # Synohora 2613 summer 2025
    1510: (-12 * H, None, None),                                               # Karpatskyi BR 17290 summer 2025
}
# Loc 2960 also holds 2 noon lapses of the summer batch, whose clock was right: that batch is not shifted.
KEEP_BATCH = {2960: '056fd79e-9691-4df8-a2b0-6ce9c1e5124c'}
DATES = {
    1529: ('2025-04-06', None), 88: (None, '2025-10-09'),          # Uzhanskyi 2011, KNNP 1809 s25: day/month swapped
    1487: (None, '2025-09-11'), 2943: ('2025-06-05', None),        # Boikivshchyna 12210, KNNP 11807 s25: swapped
    53: ('2025-06-10', None), 59: ('2025-06-23', '2025-09-22'),    # Skolivski 0306, 0313 s25
    1512: (None, '2025-09-30'), 2947: (None, '2025-09-28'),        # KNNP 1814, 12001 s25
    1513: (None, '2025-09-26'), 1542: (None, '2025-09-25'),        # KNNP 11806, Gorhany 2306 s25
    1415: (None, '2025-04-25'), 1368: (None, '2025-04-24'),        # Uzhanskyi 2001, Cheremoskyi 1608 w24-25
    67: ('2024-11-18', None), 69: ('2024-11-11', None),            # Skolivski 0305, 0320 w24-25
    1278: (None, '2024-10-06'), 1214: (None, '2024-09-15'),        # Synevyr 1903, 1912 s24
    3168: (None, '2024-02-28'), 3163: (None, '2024-01-20'),        # Skolivski 0309, 0303 w23-24
    3174: ('2023-11-21', None), 152: (None, '2024-04-29'),         # Skolivski 0317, Hutsulshchyna 1010 w23-24
    147: ('2023-11-21', None), 135: ('2023-11-21', '2024-03-08'),  # Hutsulshchyna 10160, 10180 w23-24
    3129: ('2023-11-23', None), 171: ('2023-11-30', '2024-03-28'),  # KBR 1715, Synevyr 1911 w23-24
    174: (None, '2024-03-06'), 178: (None, '2024-04-01'),          # Synohora 2601, 2605 w23-24
    173: (None, '2024-04-03'),                                     # Synohora 2611 w23-24
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    clocks = {**CLOCK, **SIGN_BY_START}
    assert not set(clocks) & set(DATES)
    todo = {loc: v for loc, v in clocks.items()} | {loc: (0, *v) for loc, v in DATES.items()}
    log = []
    with engine.connect() as c, c.begin() as tx:
        q = lambda sql, **p: c.execute(sa.text(sql), p)
        q("SET LOCAL lock_timeout = '10s'")
        inside = """select count(*), count(*) filter (where exists (select 1 from deployments d where d.location_id = :l
              and d.start_date is not null and (p.captured_at at time zone 'UTC')::date between d.start_date and coalesce(d.end_date, 'infinity'::date))),
              min(p.captured_at)::timestamp(0)::text, max(p.captured_at)::timestamp(0)::text
              from photos p join observations o on o.id = p.observation_id where o.location_id = :l"""
        for loc, (sec, start, end) in todo.items():
            name = q("select name from locations where id = :l", l=loc).scalar()
            before = tuple(q(inside, l=loc).one())
            old = [tuple(r) for r in q("""select id, start_date::text, end_date::text, n_days_working from deployments
                                          where location_id = :l order by id""", l=loc)]
            batches = []
            if sec:
                batches = [r.b for r in q("""select distinct p.upload_batch_id b from photos p join observations o on o.id = p.observation_id
                                             where o.location_id = :l""", l=loc) if str(r.b) != KEEP_BATCH.get(loc)]
                stray = q("""select count(*) from photos p left join observations o on o.id = p.observation_id
                             where p.upload_batch_id = any(:b) and o.location_id is distinct from :l""", b=batches, l=loc).scalar()
                assert stray == 0, (loc, name, 'batch shared with another location', stray)
                n = q("""update photos p set captured_at = captured_at + make_interval(secs => :s) from observations o
                         where o.id = p.observation_id and p.upload_batch_id = any(:b)""", s=sec, b=batches).rowcount
                assert n == before[0] - (2 if loc in KEEP_BATCH else 0), (loc, n, before)
                q("""update observations set series_start_time = series_start_time + make_interval(secs => :s),
                       series_end_time = series_end_time + make_interval(secs => :s) where location_id = :l
                       and id in (select observation_id from photos where upload_batch_id = any(:b))""", s=sec, l=loc, b=batches)
                q("update upload_batches set time_offset_seconds = time_offset_seconds + :s where id = any(:b)", s=sec, b=batches)
            for col, val in (('start_date', start), ('end_date', end)):
                if val:
                    r = q(f"update deployments set {col} = cast(:v as date) where location_id = :l and {col} is not null", v=val, l=loc).rowcount
                    assert r >= 1, (loc, name, col)
            if start or end:
                q("""update deployments set n_days_working = end_date - start_date
                     where location_id = :l and start_date is not null and end_date is not null""", l=loc)
            after = tuple(q(inside, l=loc).one())
            bad = q("select count(*) from deployments where location_id = :l and end_date < start_date", l=loc).scalar()
            assert not bad and after[0] == before[0], (loc, name)
            flag = '  <<< FEWER INSIDE' if after[1] < before[1] else ''
            print(f'{loc} {name}: {sec:+d} s, dates {start or "-"} {end or "-"}, inside {before[1]} -> {after[1]} of {after[0]}, '
                  f'photos {after[2]} .. {after[3]}, DB {old[0][1]} {old[0][2]}{flag}')
            log.append({'location_id': loc, 'name': name, 'shift_seconds': sec, 'batches': [str(b) for b in batches],
                        'deployments_before': old, 'inside': [before[1], after[1], after[0]]})
        print('locations', len(log), 'clocks', len(clocks), 'photos shifted', sum(x['inside'][2] for x in log if x['shift_seconds']))
        if not args.apply:
            tx.rollback()
            print('DRY RUN (rolled back). Add --apply.')
            return
        path = f'logs/fix_ct_clocks_and_dates_{datetime.now():%Y%m%d_%H%M}.json'
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(log, f, ensure_ascii=False, indent=1)
        print('old values:', path)
    print('APPLIED')


if __name__ == '__main__':
    main()
