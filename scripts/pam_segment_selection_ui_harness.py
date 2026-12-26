# SPDX-License-Identifier: AGPL-3.0-only
"""Local UI harness for /<lang>/pam/admin/segment-selection: SQLite main DB and a throwaway
PostgreSQL with the test data of tests/test_pam_segment_rates.py. Touches no real database.
Serves on http://127.0.0.1:5090; open /__login first (fake admin).

    venv/Scripts/python scripts/pam_segment_selection_ui_harness.py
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

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.pam import segment_rates  # noqa: E402
from tests.test_pam_segment_rates import SCHEMA, SQL  # noqa: E402

srv = pgserver.get_server(tempfile.mkdtemp(prefix='pam_selection_harness_'), cleanup_mode='stop')
engine = create_engine(srv.get_uri())
with engine.begin() as c:
    c.exec_driver_sql(SCHEMA + open(SQL, encoding='utf-8').read().replace('BEGIN;', '').replace('COMMIT;', ''))
segment_rates.TIME_ZONE = 'EET-2EEST,M3.5.0/3,M10.5.0/4'        # pgserver has no zone files
patch('app.pam.segment_rates_routes.get_pam_engine', return_value=engine).start()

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
    return redirect('/uk/pam/admin/segment-selection')


if __name__ == '__main__':
    try:
        app.run(port=int(os.environ.get('PORT', 5090)), debug=False, use_reloader=False)
    finally:
        srv.cleanup()
