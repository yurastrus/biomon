"""Local UI harness: filters of /pam/verification/verify on the REAL pam_db, read only.

SQLite main DB (no production users touched). Every pam_db connection is opened with
default_transaction_read_only, so an answer cannot be saved by accident. Audio and
spectrograms live on the server, so the player stays empty here (use
scripts/pam_verify_ui_harness.py for that part of the page).
Serves on http://127.0.0.1:5091; open /__login/admin or /__login/verifier first.

    venv/Scripts/python scripts/pam_verify_filters_ui_harness.py
"""
import os
import sys
import tempfile
from unittest.mock import MagicMock, patch

# A file, not :memory:: the pool is recycled after 5 minutes and the tables would vanish.
os.environ['DATABASE_URL'] = 'sqlite:///' + os.path.join(
    tempfile.mkdtemp(prefix='pam_filters_harness_'), 'main.db').replace('\\', '/')
os.environ.setdefault('SECRET_KEY', 'harness')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

patch('app.camera_traps.database.create_engine', return_value=MagicMock()).start()

from flask import redirect  # noqa: E402
from flask_login import login_user, logout_user  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.pam import utils as pam_utils  # noqa: E402

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False
pam_utils._pam_engine = create_engine(
    app.config['PAM_DATABASE_URI'], pool_pre_ping=True,
    connect_args={'options': '-c default_transaction_read_only=on'})

with app.app_context():
    from app.models import Institution, Role, User, UserInstitution
    db.create_all()
    db.session.add(Institution(id=1, code='RSNR', name_uk='ПЗ "Розточчя"', name_en='Roztochya SNR'))
    admin = User(username='harness_admin', password_hash='x')
    admin.roles.append(Role(name='admin'))
    verifier = User(username='harness_verifier', password_hash='x')
    verifier.roles.append(Role(name='pam_verifier'))
    verifier.institution_links.append(UserInstitution(institution_id=1, can_view_pam=True))
    db.session.add_all([admin, verifier])
    db.session.commit()
    ids = {'admin': admin.id, 'verifier': verifier.id}


@app.route('/__login/<who>')
def _harness_login(who):
    logout_user()
    login_user(db.session.get(User, ids[who]))
    return redirect('/uk/pam/verification/verify')


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5091, debug=False, threaded=True)
