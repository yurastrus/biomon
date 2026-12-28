# SPDX-License-Identifier: AGPL-3.0-only
"""Local UI harness for the camera-trap gallery and the flagged series list.
SQLite main DB and a throwaway PostgreSQL with 60 made-up series. Touches no
real database. http://127.0.0.1:5094/__login (admin), /__login/viewer.

    venv/Scripts/python scripts/ct_gallery_ui_harness.py
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pgserver  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

patch('app.camera_traps.database.create_engine', return_value=MagicMock()).start()

from app import create_app  # noqa: E402
from app.camera_traps import models as m  # noqa: E402
from app.camera_traps.database import CTBase  # noqa: E402
from app.extensions import db  # noqa: E402

srv = pgserver.get_server(tempfile.mkdtemp(prefix='ct_gallery_harness_'), cleanup_mode='stop')
engine = create_engine(srv.get_uri())
CTBase.metadata.create_all(engine)
s = sessionmaker(bind=engine)()
patch('app.camera_traps.routes.get_ct_session', return_value=s).start()
patch('app.camera_traps.routes.close_ct_session', side_effect=s.rollback).start()

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'

SPECIES = [(1, 'Vulpes vulpes', 'Лисиця', 'Red fox'), (2, 'Capreolus capreolus', 'Козуля', 'Roe deer'),
           (3, 'Meles meles', 'Борсук європейський дуже довга назва виду', 'Badger'), (-1, 'empty', 'Пусто', 'Empty')]
with app.app_context():
    from app.models import Institution, Role, User
    db.create_all()
    for i, name in ((100, 'admin'), (101, 'viewer')):
        u = User(id=i, username=f'harness_{name}', password_hash='x')
        u.roles.append(Role(name=name))
        db.session.add(u)
    for i, uk, eco in ((1, 'Природний заповідник «Розточчя»', 'Розточчя'), (2, 'НПП «Синевир»', 'Карпати')):
        db.session.add(Institution(id=i, name_uk=uk, code=f'I{i}', ecoregion_uk=eco))
    db.session.commit()

s.add_all([m.Species(id=i, scientific_name=n, category='x', common_name_ua=u, common_name_en=e)
           for i, n, u, e in SPECIES])
for i in (1, 2):
    s.add(m.Location(id=i, name=f'Локація <b>{i}</b>', latitude=49 + i, longitude=24.5, visibility_level=i - 1))
s.flush()
for i in (1, 2):
    s.execute(m.location_institutions.insert().values(location_id=i, institution_id=i))
for n in range(1, 61):
    when = datetime(2026, 3, 1, 6, 0) + timedelta(days=n)
    flagged = n in (58, 59)
    s.add(m.Observation(id=n, location_id=1 + n % 2, series_start_time=when, series_end_time=when,
                        status='completed', uploaded_by_id=1, flagged=flagged,
                        flag_note='це єнотовидний собака' if flagged else None))
    s.flush()
    for k in range(3):
        p = m.Photo(id=n * 10 + k, observation_id=n, original_filename=f'{k}.jpg', system_filename=f'{n}_{k}.jpg',
                    captured_at=when + timedelta(seconds=k), status='completed', is_favorite=n % 10 == 0 and k == 1)
        s.add(p)
        s.flush()
        for user in (1, 2):
            s.add(m.Identification(photo_id=p.id, user_id=user, species_id=SPECIES[n % 4][0], quantity=1))
s.commit()


def fake_photo(lang_code, photo_id, kind):
    from flask import Response
    n, k = divmod(photo_id, 10)
    return Response(f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="720">'
                    f'<rect width="100%" height="100%" fill="hsl({n * 40},35%,40%)"/><text x="50%" y="55%" '
                    f'font-size="90" text-anchor="middle" fill="#fff">{n} · {k + 1}</text></svg>',
                    mimetype='image/svg+xml')


app.view_functions['camera_traps.serve_photo_file'] = fake_photo


@app.route('/__login')
@app.route('/__login/<who>')
def _login(who='admin'):
    from flask import redirect
    from flask_login import login_user
    login_user(db.session.get(User, 100 if who == 'admin' else 101))
    return redirect('/uk/camera-traps/gallery')


if __name__ == '__main__':
    try:
        app.run(port=int(os.environ.get('PORT', 5094)), debug=False, use_reloader=False)
    finally:
        srv.cleanup()
