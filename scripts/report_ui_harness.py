"""Local UI harness for the downloadable CT and PAM reports (2026-12-01).

SQLite main DB with a fake admin and a few institutions (ids as in production,
so the camera-trap data match); ct_db, pam_db and geodata are the REAL ones
from .env, read only (the report never writes to them; jobs and the tile cache
go to instance/). Serves on http://127.0.0.1:5084; open /__login first, then
/uk/camera-traps/report or /uk/pam/report.

    venv/Scripts/python scripts/report_ui_harness.py
"""
import os
import sys

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import redirect  # noqa: E402
from flask_login import login_user  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False

INSTITUTIONS = [(1, 'RSNR', 'ПЗ "Розточчя"', 'Roztochya SNR'),
                (2, 'VYNLIS', 'Проєкт Винники', 'Vynnyky project'),
                (3, 'YNNP', 'Яворівський НПП', 'Yavoriv NNP'),
                (9, 'GSNR', 'ПЗ "Горгани"', 'Gorgany SNR'),
                (14, 'SHNNP', 'НПП "Синьогора"', 'Syniohora NNP')]

with app.app_context():
    from app.models import Institution, Role, User, UserInstitution
    db.create_all()
    for iid, code, uk, en in INSTITUTIONS:
        db.session.add(Institution(id=iid, code=code, name_uk=uk, name_en=en))
    admin = User(username='harness_admin', password_hash='x')
    admin.roles.append(Role(name='admin'))
    db.session.add(admin)
    db.session.commit()
    admin_id = admin.id
    # Analyst who only sees RSNR: report opens, coordinates are shifted.
    analyst = User(username='harness_analyst', password_hash='x')
    analyst.roles.append(Role(name='analyst'))
    analyst.institution_links.append(UserInstitution(institution_id=1, can_view_ct=True, can_view_pam=True))
    db.session.add(analyst)
    db.session.commit()
    analyst_id = analyst.id


@app.route('/__login/analyst')
def _harness_login_analyst():
    from app.models import User
    login_user(db.session.get(User, analyst_id))
    return redirect('/uk/pam')


@app.route('/__login')
def _harness_login():
    from app.models import User
    login_user(db.session.get(User, admin_id))
    return redirect('/uk/camera-traps/report')


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5084, debug=False, threaded=True)
