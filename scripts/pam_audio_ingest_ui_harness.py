# SPDX-License-Identifier: AGPL-3.0-only
"""Local UI harness for /<lang>/pam/admin/audio (audio upload queue).

SQLite main DB and a throwaway embedded PostgreSQL (dev package ``pgserver``) with
migration 0020 applied: touches no real database. Uploaded files go to a temp
folder. Serves on http://127.0.0.1:5089; open /__login first (fake admin).

    venv/Scripts/python scripts/pam_audio_ingest_ui_harness.py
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

root = tempfile.mkdtemp(prefix='pam_audio_harness_')
srv = pgserver.get_server(os.path.join(root, 'pg'), cleanup_mode='stop')
engine = create_engine(srv.get_uri())
with engine.begin() as c:
    c.exec_driver_sql("""
        CREATE TABLE locations (location_id serial PRIMARY KEY, location_name text);
        CREATE TABLE recordings (recording_id serial PRIMARY KEY, filename varchar UNIQUE NOT NULL,
            location_id int NOT NULL, datetime_start timestamptz, duration_minutes numeric DEFAULT 5);
        CREATE TABLE pam_settings (key text PRIMARY KEY, value text, updated_at timestamp, updated_by text);
        INSERT INTO locations (location_name) VALUES ('Verestchytsia pond'), ('Znesinnia 2');""")
    c.exec_driver_sql(open(os.path.join(ROOT, 'app', 'pam', 'migrations', '0020_audio_ingest.sql'),
                           encoding='utf-8').read().replace('BEGIN;', '').replace('COMMIT;', ''))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402

patch('app.pam.audio_routes.get_pam_db_connection', side_effect=engine.connect).start()

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False
app.config['PAM_AUDIO_PATH'] = os.path.join(root, 'audio')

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
    return redirect('/uk/pam/admin/audio')


if __name__ == '__main__':
    print('uploads land in', app.config['PAM_AUDIO_PATH'])
    try:
        app.run(port=int(os.environ.get('PORT', 5089)), debug=False, use_reloader=False)
    finally:
        srv.cleanup()
