# SPDX-License-Identifier: AGPL-3.0-only
"""Link six winter 2024-25 CT deployments to their existing locations (location_id was NULL). Dry run by default, --apply writes."""
import os
import sys

import sqlalchemy as sa
from dotenv import load_dotenv

# deployment id -> (location id, number of its photos), checked 2026-12-23
PAIRS = {3036: (3262, 35), 3037: (3263, 132), 3038: (3264, 45), 3033: (3265, 210), 3035: (3266, 82), 3039: (3267, 275)}

load_dotenv()
with sa.create_engine(os.environ['CT_DATABASE_URL'].strip("'\"")).connect() as c:
    for dep, (loc, n) in PAIRS.items():
        q = lambda s: c.execute(sa.text(s), {'d': dep, 'l': loc})
        a, b = q('select (select name from deployments where id=:d), (select name from locations where id=:l)').one()
        key = lambda s: ''.join(ch for ch in s if ch.isalnum())
        assert key(a) == key(b), (a, b)
        assert q('select count(*) from deployments where location_id=:l').scalar() == 0
        assert q('select count(*) from photos p join observations o on o.id=p.observation_id where o.location_id=:l').scalar() == n
        assert q('update deployments set location_id=:l where id=:d and location_id is null').rowcount == 1
        print(a, '->', loc, n, 'photos')
    if '--apply' in sys.argv:
        c.commit()
        print('APPLIED')
    else:
        c.rollback()
        print('DRY RUN')
