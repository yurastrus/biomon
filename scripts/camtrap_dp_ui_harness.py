"""Local UI harness for the CT data export page with Camtrap DP (2026-12-14).

SQLite main DB with a fake admin and a few institutions (ids as in production,
so the camera-trap data match); ct_db is the REAL one from .env, read only
(the export never writes to it). Serves on http://127.0.0.1:5087; open /__login first, then
/uk/camera-traps/data-export.

    venv/Scripts/python scripts/camtrap_dp_ui_harness.py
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
    from app.models import Institution, Role, User
    db.create_all()
    for iid, code, uk, en in INSTITUTIONS:
        db.session.add(Institution(id=iid, code=code, name_uk=uk, name_en=en))
    admin = User(username='harness_admin', password_hash='x')
    admin.roles.append(Role(name='admin'))
    db.session.add(admin)
    db.session.commit()
    admin_id = admin.id


@app.route('/__login')
def _harness_login():
    from app.models import User
    login_user(db.session.get(User, admin_id))
    return redirect('/uk/camera-traps/data-export')


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5087, debug=False, threaded=True)
