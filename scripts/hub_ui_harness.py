"""Local UI harness for the CT and PAM hub pages as different users (2026-12-08).

SQLite main DB (no production users touched); ct_db and pam_db are the REAL ones
from .env, read only (the hubs only read). Serves on http://127.0.0.1:5087:

    /__login/verifier   ct_verifier + pam_verifier of institution 1, nothing else
    /__login/admin      admin
    then /uk/camera-traps/ and /uk/pam (or ?next=/uk/pam)

    venv/Scripts/python scripts/hub_ui_harness.py
"""
import os
import sys

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import redirect, request  # noqa: E402
from flask_login import login_user, logout_user  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False

with app.app_context():
    from app.models import Institution, Role, User, UserInstitution
    db.create_all()
    db.session.add(Institution(id=1, code='RSNR', name_uk='ПЗ "Розточчя"', name_en='Roztochya SNR'))
    admin = User(username='harness_admin', password_hash='x')
    admin.roles.append(Role(name='admin'))
    verifier = User(username='harness_verifier', password_hash='x')
    verifier.roles.append(Role(name='ct_verifier'))
    verifier.roles.append(Role(name='pam_verifier'))
    verifier.institution_links.append(
        UserInstitution(institution_id=1, can_view_ct=True, can_view_pam=True))
    db.session.add_all([admin, verifier])
    db.session.commit()
    ids = {'admin': admin.id, 'verifier': verifier.id}


@app.route('/__login')
@app.route('/__login/<who>')
def _harness_login(who='verifier'):
    from app.models import User
    logout_user()
    login_user(db.session.get(User, ids.get(who, ids['verifier'])))
    return redirect(request.args.get('next', '/uk/camera-traps/'))


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5087, debug=False, threaded=True)
