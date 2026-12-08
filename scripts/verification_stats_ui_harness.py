"""Local UI harness for the per-institution verification statistics page (2026-12-08).

SQLite main DB with institutions whose ids match production, an admin and a
verifier with camera-trap access to institution 1 only; ct_db is the REAL one
from .env, read only (the page never writes). Users of the votes are not in the
SQLite DB, so they show as "User (ID: N)". Serves on http://127.0.0.1:5086:

    /__login          admin, then /uk/camera-traps/institution-stats
    /__login/verifier verifier of institution 1 (others must give 404)

    venv/Scripts/python scripts/verification_stats_ui_harness.py
"""
import os
import sys

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import redirect  # noqa: E402
from flask_login import login_user, logout_user  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False

INSTITUTIONS = [(1, 'RSNR', 'ПЗ "Розточчя"', 'Roztochya SNR'),
                (2, 'VYNLIS', 'Проєкт Винники', 'Vynnyky project'),
                (3, 'YNNP', 'Яворівський НПП', 'Yavoriv NNP'),
                (6, 'I6', 'Установа 6', 'Institution 6'),
                (9, 'GSNR', 'ПЗ "Горгани"', 'Gorgany SNR'),
                (14, 'SHNNP', 'НПП "Синьогора"', 'Syniohora NNP')]

with app.app_context():
    from app.models import Institution, Role, User, UserInstitution
    db.create_all()
    for iid, code, uk, en in INSTITUTIONS:
        db.session.add(Institution(id=iid, code=code, name_uk=uk, name_en=en))
    admin = User(username='harness_admin', password_hash='x')
    admin.roles.append(Role(name='admin'))
    verifier = User(username='harness_verifier', password_hash='x')
    verifier.roles.append(Role(name='ct_verifier'))
    verifier.institution_links.append(UserInstitution(institution_id=1, can_view_ct=True))
    db.session.add_all([admin, verifier])
    db.session.commit()
    ids = {'admin': admin.id, 'verifier': verifier.id}


@app.route('/__login')
@app.route('/__login/<who>')
def _harness_login(who='admin'):
    from app.models import User
    logout_user()
    login_user(db.session.get(User, ids.get(who, ids['admin'])))
    return redirect('/uk/camera-traps/institution-stats')


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5086, debug=False, threaded=True)
