# SPDX-License-Identifier: AGPL-3.0-only
"""Local UI harness for /<lang>/pam/import: SQLite main DB and a throwaway PostgreSQL with the
schema of tests/test_pam_audio_worker.py, so files are really imported. Touches no real database.
Serves on http://127.0.0.1:5095; open /__login first (fake admin).

Species thresholds: Parus major 0.9, Strix aluco 0.5, Hyla orientalis 0.1.
Model 2 (Perch) has no automatic mode. After an import /__detections lists what is stored.

    venv/Scripts/python scripts/pam_import_ui_harness.py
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
from sqlalchemy import create_engine, text  # noqa: E402

patch('app.camera_traps.database.create_engine', return_value=MagicMock()).start()

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from tests.test_pam_audio_worker import SCHEMA  # noqa: E402

srv = pgserver.get_server(tempfile.mkdtemp(prefix='pam_import_harness_'), cleanup_mode='stop')
engine = create_engine(srv.get_uri())
with engine.begin() as c:
    c.exec_driver_sql(SCHEMA + ''.join(
        open(os.path.join(ROOT, 'app', 'pam', 'migrations', n), encoding='utf-8').read()
        for n in ('0020_audio_ingest.sql', '0021_audio_no_copy.sql', '0022_classifier_versions.sql')
    ).replace('BEGIN;', '').replace('COMMIT;', '') + """
        ALTER TABLE locations ADD location_name_en text, ADD lat real DEFAULT 49.93, ADD lon real DEFAULT 23.72;
        ALTER TABLE detections ADD conf_perch_v2 real;
        CREATE TABLE location_institutions (location_id int, institution_id int);
        CREATE TABLE biotopes (id int, name_ua text, name_en text);
        INSERT INTO models VALUES (1, 'BirdNET', '2.4', '', 'confidence'), (2, 'Perch', 'v2', '', 'conf_perch_v2');
        INSERT INTO species (scientific_name, common_name_en) VALUES ('Hyla orientalis', 'Eastern Tree Frog')
            ON CONFLICT DO NOTHING;
        UPDATE species SET audio_min_confidence = 0.1 WHERE scientific_name = 'Hyla orientalis';""")
patch('app.pam.routes.get_pam_engine', return_value=engine).start()
patch('app.pam.routes.get_pam_db_connection', side_effect=engine.connect).start()

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False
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
    return redirect('/uk/pam/import')


@app.route('/__detections')
def _detections():
    with engine.connect() as c:
        return {'rows': [list(r) for r in c.execute(text(
            'SELECT s.scientific_name, round(d.confidence::numeric, 2)::text, round(d.conf_perch_v2::numeric, 2)::text '
            'FROM detections d JOIN species s USING (species_id) ORDER BY 1, d.start_s'))]}


if __name__ == '__main__':
    try:
        app.run(port=int(os.environ.get('PORT', 5095)), debug=False, use_reloader=False)
    finally:
        srv.cleanup()
