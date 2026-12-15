# SPDX-License-Identifier: AGPL-3.0-only
"""Local UI harness for /<lang>/pam/soundscape (Beta).

SQLite main DB and a throwaway embedded PostgreSQL (dev package ``pgserver``, fresh on
every start) with migration 0013 applied: touches no real database. Serves on
http://127.0.0.1:5088; open /__login first. The DB URI is also written to
``instance/soundscape_harness_uri.txt``.

Fill it with real computed data from the ``soundscape`` repository (its venv):

    venv/Scripts/python scripts/pam_soundscape_ui_harness.py           # prints the DB URI
    <soundscape>/venv/Scripts/python -m soundscape.cli load --out F:/soundscape_results/all_v3 \
        --db-url $(cat instance/soundscape_harness_uri.txt) --seed-harness-locations
"""
import os
import sys
import tempfile
from unittest.mock import MagicMock, patch

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pgserver  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402

patch('app.camera_traps.database.create_engine', return_value=MagicMock()).start()

SCHEMA = """
CREATE TABLE IF NOT EXISTS locations (location_id integer PRIMARY KEY, location_name text,
    location_name_en text, lat double precision, lon double precision,
    lat_public double precision, lon_public double precision, visibility_level integer DEFAULT 0);
CREATE TABLE IF NOT EXISTS institutions (id integer PRIMARY KEY, name_uk text, name_en text);
CREATE TABLE IF NOT EXISTS location_institutions (location_id integer, institution_id integer);
CREATE TABLE IF NOT EXISTS biotopes (id integer PRIMARY KEY, name_ua text, name_en text);
CREATE TABLE IF NOT EXISTS location_biotopes (location_id integer, biotope_id integer);
"""

srv = pgserver.get_server(tempfile.mkdtemp(prefix='pam_ss_harness_'), cleanup_mode='stop')
engine = create_engine(srv.get_uri())
with engine.begin() as c:
    c.exec_driver_sql(SCHEMA)
    c.exec_driver_sql(open(os.path.join(ROOT, 'app', 'pam', 'migrations', '0013_soundscape.sql'),
                           encoding='utf-8').read())
print('Harness pam_db URI:', srv.get_uri(), flush=True)
with open(os.path.join(ROOT, 'instance', 'soundscape_harness_uri.txt'), 'w') as f:
    f.write(srv.get_uri())

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402

patch('app.pam.soundscape_routes.get_pam_db_connection', side_effect=lambda: engine.connect()).start()

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'

with app.app_context():
    from app.models import Role, User
    db.create_all()
    admin = User(id=100, username='harness_admin', password_hash='x')
    admin.roles.append(Role(name='admin'))
    db.session.add(admin)
    db.session.commit()


@app.route('/__login')
def _login():
    from flask import redirect
    from flask_login import login_user
    login_user(db.session.get(User, 100))
    return redirect('/uk/pam/soundscape')


if __name__ == '__main__':
    try:
        app.run(port=int(os.environ.get('PORT', 5088)), debug=False, use_reloader=False)
    finally:
        srv.cleanup()
