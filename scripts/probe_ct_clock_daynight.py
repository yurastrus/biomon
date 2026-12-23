# SPDX-License-Identifier: AGPL-3.0-only
"""
Find camera traps whose clock is wrong by about 12 h (AM/PM), read only.

For up to 70 series per location one frame is classed as night (infrared grey or
mostly black) or day (colour) and compared with the sun elevation at the
location for the recorded time and for the time shifted by 12 h. Run it where the
thumbnails are (the server); archived series have no file any more and are skipped,
so check new uploads soon. Few frames prove little: confirm with the staff photos
at installation and removal. Dense forest gives infrared frames by day.

    venv/bin/python -m scripts.probe_ct_clock_daynight [--since 2026-01-01]
"""
import argparse
import collections
import math
import os
from datetime import timedelta, timezone
from multiprocessing import Pool
from zoneinfo import ZoneInfo

import numpy as np
import sqlalchemy as sa
from dotenv import load_dotenv
from PIL import Image

KYIV = ZoneInfo('Europe/Kyiv')


def sun_elevation(t, lat, lon):
    u = t.replace(tzinfo=KYIV).astimezone(timezone.utc)
    h = u.hour + u.minute / 60
    g = 2 * math.pi / 365 * (u.timetuple().tm_yday - 1 + (h - 12) / 24)
    eq = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                   - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
           - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g))
    ha, la = math.radians((h * 60 + eq + 4 * lon) / 4 - 180), math.radians(lat)
    return math.degrees(math.asin(math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha)))


def is_night_frame(path):
    try:
        im = Image.open(path)
        im.draft('RGB', (160, 120))
        a = np.asarray(im.convert('RGB').resize((80, 60))).astype(float)[7:50]
    except OSError:
        return None
    return bool((a.max(2) - a.min(2)).mean() < 6 or (a.mean(2) < 35).mean() > .6)


def agreement(frames, lat, lon, hours):
    ok = total = 0
    for t, night in frames:
        e = sun_elevation(t + timedelta(hours=hours), lat, lon)
        if e > 4 or e < -7:
            total += 1
            ok += night == (e < -7)
    return ok / total if total else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--since', default='2015-01-01')
    args = ap.parse_args()
    load_dotenv(os.environ.get('BIOMON_ENV') or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env'))
    folder = os.path.join(os.environ['CAMERA_TRAP_UPLOAD_PATH'].strip("'\""), 'pending_photos', 'thumbnails')
    engine = sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\""))
    with engine.connect() as c:
        c.execute(sa.text('SET TRANSACTION READ ONLY'))
        rows = c.execute(sa.text("""
            select l.id, l.name, l.latitude, l.longitude, q.system_filename, q.captured_at at time zone 'UTC' as taken
              from (select o.location_id, p.system_filename, p.captured_at,
                           row_number() over (partition by o.location_id order by md5(p.id::text)) n
                      from observations o join lateral (select id, system_filename, captured_at from photos
                             where observation_id = o.id and status <> 'archived' order by id limit 1) p on true
                     where p.captured_at >= :since) q
              join locations l on l.id = q.location_id
             where q.n <= 70 and l.latitude is not null"""), {'since': args.since}).all()
    with Pool(2) as pool:
        night = pool.map(is_night_frame, [os.path.join(folder, r.system_filename) for r in rows], chunksize=50)
    frames, place = collections.defaultdict(list), {}
    for r, n in zip(rows, night):
        if n is not None:
            frames[r.id].append((r.taken, n))
            place[r.id] = (r.name, float(r.latitude), float(r.longitude))
    print(len(rows), 'frames sampled,', sum(map(len, frames.values())), 'readable,', len(frames), 'locations')
    found = []
    for loc, fr in frames.items():
        name, lat, lon = place[loc]
        now, shifted = agreement(fr, lat, lon, 0), agreement(fr, lat, lon, 12)
        if now is not None and shifted is not None and shifted > now:
            found.append((now - shifted, loc, name, len(fr), now, shifted))
    for _, loc, name, n, now, shifted in sorted(found):
        print(f'{loc}\t{name}\tframes {n}\tagrees now {now:.0%}\tafter 12 h {shifted:.0%}')


if __name__ == '__main__':
    main()
