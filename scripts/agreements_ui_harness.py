"""Local UI harness for signed agreements (app/agreements, 2026-12).

SQLite main DB only: the four agreement texts are imported from legal/drafts,
owners of public locations are faked through AGREEMENTS_PUBLIC_OWNERS (no ct_db /
pam_db access). Enforcement and the terms gate are on. Serves on
http://127.0.0.1:5087:

    /__login            admin, then /uk/admin/users (status chips, buttons)
    /__login/manager    manager of Park A, unsigned: banner, /uk/agreements/sign
    /__login/old        manager of Park A, grandfathered (works until the button)
    /__login/verifier   CT verifier: volunteer agreement for the public owner
    /__login/new        plain viewer: the terms gate

    venv/Scripts/python scripts/agreements_ui_harness.py
"""
import os
import sys

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from flask import redirect  # noqa: E402
from flask_login import login_user, logout_user  # noqa: E402

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config.update(WTF_CSRF_ENABLED=False, AGREEMENTS_ENFORCED=True,
                  TERMS_ACCEPTANCE_REQUIRED=True,
                  AGREEMENTS_PUBLIC_OWNERS={'ct': {1}, 'pam': {1}})

with app.app_context(), app.test_request_context('/uk/'):
    from app.agreements.models import AgreementGrandfathered, AgreementSignature
    from app.docs.bundle import import_bundle
    from app.docs.models import DocTopic
    from app.models import Institution, Role, User, UserInstitution
    db.create_all()
    db.session.add_all([
        Institution(id=1, code='RSNR', name_uk='ПЗ "Розточчя"', name_en='Roztochya SNR'),
        Institution(id=2, code='PA', name_uk='НПП "Парк А"', name_en='Park A NNP'),
        DocTopic(code='general', name_uk='Загальне', name_en='General', position=0)])
    roles = {n: Role(name=n) for n in ('admin', 'manager', 'ct_verifier', 'viewer')}
    users = {}
    for key, role in (('admin', 'admin'), ('manager', 'manager'), ('old', 'manager'),
                      ('verifier', 'ct_verifier'), ('new', 'viewer')):
        u = User(username=f'h_{key}', password_hash='x', first_name='Тест',
                 last_name=key.capitalize(), email=f'{key}@example.invalid')
        u.roles.append(roles[role])
        users[key] = u
    for key in ('manager', 'old'):
        users[key].institution_links.append(UserInstitution(
            institution_id=2, can_view_ct=True, can_manage_ct=True, can_export_ct=True))
    db.session.add_all(users.values())
    db.session.commit()
    for folder in sorted(os.listdir(os.path.join(ROOT, 'legal', 'drafts'))):
        import_bundle(os.path.join(ROOT, 'legal', 'drafts', folder), users['admin'])
    db.session.add(AgreementGrandfathered(user_id=users['old'].id, institution_id=2, kind='data'))
    db.session.add(AgreementGrandfathered(user_id=users['old'].id, institution_id=1,
                                          kind='volunteer'))
    for key in ('admin', 'manager', 'old', 'verifier'):
        db.session.add(AgreementSignature(user_id=users[key].id, kind='terms',
                                          institution_ids=[], institution_names=[], documents=[]))
    db.session.commit()
    ids = {k: u.id for k, u in users.items()}


@app.route('/__login')
@app.route('/__login/<who>')
def _harness_login(who='admin'):
    from app.models import User
    logout_user()
    login_user(db.session.get(User, ids.get(who, ids['admin'])))
    return redirect('/uk/admin/users' if who == 'admin' else '/uk/profile')


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5087, debug=False, threaded=True)
