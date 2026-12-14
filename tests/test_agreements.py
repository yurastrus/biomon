"""Signed agreements (app/agreements): who must sign, what waits, the pages.

The test configuration switches enforcement off (existing tests create users
with rights and no signatures), so every test here switches it on itself with
the ``enforce`` fixture. Owners of public locations come from the
``AGREEMENTS_PUBLIC_OWNERS`` config hook instead of ct_db / pam_db.
"""
from unittest.mock import patch

import pytest
from flask import g


@pytest.fixture
def enforce(app, monkeypatch):
    """Switch enforcement on; returns a dict to set public owners per module."""
    owners = {'ct': set(), 'pam': set()}
    monkeypatch.setitem(app.config, 'AGREEMENTS_ENFORCED', True)
    monkeypatch.setitem(app.config, 'AGREEMENTS_PUBLIC_OWNERS', owners)
    return owners


@pytest.fixture
def docs_pages(db_session, make_user):
    """The four agreement pages in both languages, with a revision each."""
    from app.docs.models import DocTopic, DocPage, DocPageTranslation, DocRevision
    topic = DocTopic(code='general', name_uk='Загальне', position=0)
    db_session.add(topic)
    db_session.flush()
    slugs = ('terms-of-use', 'privacy-policy', 'volunteer-verifier-agreement',
             'data-user-agreement')
    pages = {}
    for slug in slugs:
        page = DocPage(slug=slug, topic_id=topic.id, published=True, locked=True)
        db_session.add(page)
        db_session.flush()
        for lang in ('uk', 'en'):
            body = f'Текст {slug} {lang}\n\n## Розділ\n\nЗміст.'
            db_session.add(DocPageTranslation(page_id=page.id, lang=lang,
                                              title=f'{slug} {lang}', body=body))
            db_session.add(DocRevision(page_id=page.id, page_slug=slug, lang=lang,
                                       action='create', title=f'{slug} {lang}', body=body))
        pages[slug] = page
    db_session.commit()
    return pages


@pytest.fixture
def institutions(db_session):
    from app.models import Institution
    a = Institution(name_uk='Парк А', name_en='Park A', code='PA')
    b = Institution(name_uk='Парк Б', name_en='Park B', code='PB')
    db_session.add_all([a, b])
    db_session.commit()
    return a, b


def _link(user, inst, **flags):
    from app.models import UserInstitution
    from app.extensions import db
    user.institution_links.append(UserInstitution(institution_id=inst.id, **flags))
    db.session.commit()


def _login(app, user):
    cl = app.test_client()
    with cl.session_transaction() as sess:
        sess['_user_id'] = str(user.id)
        sess['_fresh'] = True
    return cl


def _fresh(user):
    """Next access helper call recomputes the state (as a new request would)."""
    from app.agreements import core
    core.forget(user)
    g.pop('_login_user', None)


def _sign(db_session, user, kind, inst_ids):
    from app.agreements.models import AgreementSignature
    db_session.add(AgreementSignature(user_id=user.id, kind=kind, institution_ids=list(inst_ids),
                                      institution_names=[], documents=[]))
    db_session.commit()
    _fresh(user)


def _grandfather(db_session, user, inst, kind):
    from app.agreements.models import AgreementGrandfathered
    db_session.add(AgreementGrandfathered(user_id=user.id, institution_id=inst.id, kind=kind))
    db_session.commit()
    _fresh(user)


# ── The rule (pure) ──────────────────────────────────────────────────────────

def test_needs_by_role(db_session, make_user, institutions, enforce, docs_pages):
    from app.agreements import core
    a, b = institutions
    verifier = make_user('ver', roles=('ct_verifier',))
    analyst = make_user('ana', roles=('analyst',))
    admin = make_user('adm', roles=('admin',))
    _link(verifier, a, can_view_ct=True)
    _link(analyst, a, can_view_ct=True, can_export_ct=True)
    _link(admin, a, can_view_ct=True)
    owners = {'ct': {b.id}, 'pam': set()}

    assert core.needs(verifier, public_owners=owners) == {a.id: 'volunteer', b.id: 'volunteer'}
    # analyst implies ct_verifier: data for own institution, volunteer for public owner
    assert core.needs(analyst, public_owners=owners) == {a.id: 'data', b.id: 'volunteer'}
    assert core.needs(admin, public_owners=owners) == {}


def test_link_without_any_flag_needs_nothing(db_session, make_user, institutions, enforce):
    from app.agreements import core
    a, _b = institutions
    viewer = make_user('viewer', roles=('viewer',))
    _link(viewer, a)
    assert core.needs(viewer, public_owners={'ct': set(), 'pam': set()}) == {}


def test_coverage_levels(db_session, make_user, institutions, enforce, docs_pages):
    from app.agreements import core
    from app.agreements.models import AgreementSignature, AgreementGrandfathered
    a, b = institutions
    user = make_user('m', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    owners = {'ct': set(), 'pam': set()}

    volunteer_sig = AgreementSignature(kind='volunteer', institution_ids=[a.id])
    data_sig = AgreementSignature(kind='data', institution_ids=[a.id])
    assert core.evaluate(user, [volunteer_sig], [], public_owners=owners)['pending'] == {a.id: 'data'}
    assert core.evaluate(user, [data_sig], [], public_owners=owners)['pending'] == {}
    gf = AgreementGrandfathered(user_id=user.id, institution_id=a.id, kind='data')
    st = core.evaluate(user, [], [gf], public_owners=owners)
    assert st['pending'] == {} and st['grandfathered'] == {a.id}
    weak_gf = AgreementGrandfathered(user_id=user.id, institution_id=a.id, kind='volunteer')
    assert core.evaluate(user, [], [weak_gf], public_owners=owners)['pending'] == {a.id: 'data'}


def test_missing_text_withholds_nothing(db_session, make_user, institutions, enforce):
    """No agreement pages on the site: nobody could sign, so nothing waits."""
    a, _b = institutions
    user = make_user('m', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True, can_export_ct=True)
    _fresh(user)
    assert user.allowed_institution_ids('ct') == [a.id]
    assert user.manage_institution_ids('ct') == [a.id]


def test_enforcement_off_withholds_nothing(app, db_session, make_user, institutions,
                                           docs_pages, monkeypatch):
    monkeypatch.setitem(app.config, 'AGREEMENTS_ENFORCED', False)
    a, _b = institutions
    user = make_user('m', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _fresh(user)
    assert user.manage_institution_ids('ct') == [a.id]


# ── Rights wait for the signature ────────────────────────────────────────────

def test_unsigned_rights_are_withheld_then_granted(db_session, make_user, institutions,
                                                   enforce, docs_pages):
    a, b = institutions
    user = make_user('m', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True, can_export_ct=True,
          can_view_pam=True, can_export_pam=True)
    _link(user, b, can_view_ct=True)
    _fresh(user)
    assert user.allowed_institution_ids('ct') == []
    assert user.manage_institution_ids('ct') == []
    assert user.export_institution_ids('pam') == []
    assert user.module_institutions('ct') == []
    assert user.export_institutions == []

    _sign(db_session, user, 'data', [a.id])
    assert user.allowed_institution_ids('ct') == [a.id]
    assert user.manage_institution_ids('ct') == [a.id]
    assert user.export_institution_ids('pam') == [a.id]
    assert [i.id for i in user.export_institutions_for('ct')] == [a.id]


def test_grandfathered_rights_keep_working(db_session, make_user, institutions, enforce,
                                          docs_pages):
    a, _b = institutions
    user = make_user('m', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _grandfather(db_session, user, a, 'data')
    assert user.manage_institution_ids('ct') == [a.id]


def test_submodule_access_helpers_follow(db_session, make_user, institutions, enforce,
                                         docs_pages):
    """shared-ct / shared-pam ask the host through these helpers."""
    from app.camera_traps import access as ct_access
    from app.pam import access as pam_access
    a, _b = institutions
    user = make_user('m', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True, can_view_pam=True, can_manage_pam=True)
    _fresh(user)
    assert ct_access.manage_institution_ids(user) == []
    assert pam_access.allowed_institution_ids(user) == []
    assert not ct_access.manages_any(user)
    _sign(db_session, user, 'data', [a.id])
    assert ct_access.manage_institution_ids(user) == [a.id]
    assert pam_access.allowed_institution_ids(user) == [a.id]


def test_verifier_role_waits_for_public_owner(db_session, make_user, institutions, enforce,
                                              docs_pages):
    a, _b = institutions
    enforce['ct'] = {a.id}
    user = make_user('v', roles=('ct_verifier',))
    _fresh(user)
    assert not user.has_role('ct_verifier')
    assert user.has_role('viewer')
    _sign(db_session, user, 'volunteer', [a.id])
    assert user.has_role('ct_verifier')


def test_verifier_role_kept_when_owner_need_is_raised_to_data(db_session, make_user,
                                                              institutions, enforce, docs_pages):
    """Volunteer signed, then analyst added: institution rights wait for the data
    agreement, the verifier role (public locations) does not (test_license case)."""
    from app.pam import access as pam_access
    a, _b = institutions
    enforce['pam'] = {a.id}
    user = make_user('va', roles=('pam_verifier', 'analyst'))
    _link(user, a, can_view_pam=True, can_export_pam=True)
    _sign(db_session, user, 'volunteer', [a.id])
    _fresh(user)
    assert user.has_role('pam_verifier')
    assert pam_access.allowed_institution_ids(user) == []
    _sign(db_session, user, 'data', [a.id])
    assert pam_access.allowed_institution_ids(user) == [a.id]


def test_verifier_role_withheld_without_any_signature(db_session, make_user, institutions,
                                                     enforce, docs_pages):
    a, _b = institutions
    enforce['pam'] = {a.id}
    user = make_user('vb', roles=('pam_verifier', 'analyst'))
    _link(user, a, can_view_pam=True)
    _fresh(user)
    assert not user.has_role('pam_verifier')


def test_pam_verifier_not_affected_by_ct_owner(db_session, make_user, institutions, enforce,
                                               docs_pages):
    a, _b = institutions
    enforce['ct'] = {a.id}
    user = make_user('p', roles=('pam_verifier',))
    _fresh(user)
    assert user.has_role('pam_verifier')


def test_admin_never_waits(db_session, make_user, institutions, enforce, docs_pages):
    a, _b = institutions
    enforce['ct'] = {a.id}
    admin = make_user('adm', roles=('admin',))
    _link(admin, a, can_view_ct=True, can_manage_ct=True)
    _fresh(admin)
    assert admin.allowed_institution_ids('ct') == [a.id]
    assert admin.has_role('ct_verifier')


# ── Signing page ─────────────────────────────────────────────────────────────

def test_sign_page_lists_institutions_and_signs(app, db_session, make_user, institutions,
                                                enforce, docs_pages):
    from app.agreements.models import AgreementSignature
    a, b = institutions
    enforce['ct'] = {b.id}
    user = make_user('m', roles=('manager',))
    user.first_name, user.last_name = 'Дарія', 'Тест'
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    cl = _login(app, user)

    page = cl.get('/uk/agreements/sign')
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert 'Парк А' in html and 'Парк Б' in html
    assert 'Текст data-user-agreement uk' in html
    assert 'Текст volunteer-verifier-agreement uk' in html
    assert 'name="accept_data"' in html and 'name="accept_volunteer"' in html
    # the signature is typed by the person, never prefilled from the profile
    assert 'value="Дарія Тест"' not in html
    assert 'id="typed_name" required minlength="3" maxlength="200"\n                   value=""' in html

    snapshot = f'data:{a.id};volunteer:{b.id}'
    g.pop('_login_user', None)
    bad = cl.post('/uk/agreements/sign', data={'snapshot': snapshot, 'typed_name': 'Дарія Тест',
                                               'accept_data': 'yes'})
    assert bad.status_code == 200
    assert AgreementSignature.query.count() == 0

    g.pop('_login_user', None)
    ok = cl.post('/uk/agreements/sign', data={'snapshot': snapshot, 'typed_name': 'Дарія Тест',
                                              'accept_data': 'yes', 'accept_volunteer': 'yes'})
    assert ok.status_code == 302
    sigs = {s.kind: s for s in AgreementSignature.query.all()}
    assert sigs['data'].institution_ids == [a.id]
    assert sigs['data'].institution_names == ['Парк А']
    assert sigs['volunteer'].institution_ids == [b.id]
    assert sigs['data'].typed_name == 'Дарія Тест'
    assert sigs['data'].documents[0]['slug'] == 'data-user-agreement'
    assert sigs['data'].documents[0]['revision_id'] is not None
    _fresh(user)
    assert user.manage_institution_ids('ct') == [a.id]
    assert user.has_role('ct_verifier')


def test_sign_rejects_changed_list(app, db_session, make_user, institutions, enforce, docs_pages):
    from app.agreements.models import AgreementSignature
    a, b = institutions
    user = make_user('m', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _link(user, b, can_view_ct=True)
    cl = _login(app, user)
    resp = cl.post('/uk/agreements/sign', data={'snapshot': f'data:{a.id}', 'typed_name': 'Ім Пр',
                                                'accept_data': 'yes'})
    assert resp.status_code == 200
    assert AgreementSignature.query.count() == 0


def test_sign_requires_name(app, db_session, make_user, institutions, enforce, docs_pages):
    from app.agreements.models import AgreementSignature
    a, _b = institutions
    user = make_user('m', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    cl = _login(app, user)
    cl.post('/uk/agreements/sign', data={'snapshot': f'data:{a.id}', 'typed_name': ' ',
                                         'accept_data': 'yes'})
    assert AgreementSignature.query.count() == 0


def test_sign_page_without_pending_redirects(app, db_session, make_user, enforce, docs_pages):
    user = make_user('nobody', roles=('viewer',))
    cl = _login(app, user)
    assert cl.get('/uk/agreements/sign').status_code == 302


def test_banner_and_login_redirect(app, db_session, make_user, institutions, enforce,
                                   docs_pages):
    a, _b = institutions
    user = make_user('m', password='pass', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    cl = app.test_client()
    resp = cl.post('/uk/login', data={'username': 'm', 'password': 'pass'})
    assert resp.status_code == 302
    assert '/uk/agreements/sign' in resp.headers['Location']
    g.pop('_login_user', None)
    profile = cl.get('/uk/profile').get_data(as_text=True)
    assert 'agreements-banner' in profile


def test_signed_copy_visible_to_owner_only(app, db_session, make_user, institutions, enforce,
                                           docs_pages):
    from app.agreements.models import AgreementSignature
    from app.docs.models import DocRevision
    a, _b = institutions
    owner = make_user('owner', roles=('manager',))
    other = make_user('other', roles=('manager',))
    rev = DocRevision.query.filter_by(page_slug='data-user-agreement', lang='uk').first()
    sig = AgreementSignature(user_id=owner.id, kind='data', institution_ids=[a.id],
                             institution_names=['Парк А'], typed_name='Власник',
                             documents=[{'slug': 'data-user-agreement', 'lang': 'uk',
                                         'revision_id': rev.id}])
    db_session.add(sig)
    db_session.commit()
    resp = _login(app, owner).get(f'/uk/agreements/signed/{sig.id}')
    assert resp.status_code == 200
    assert 'Текст data-user-agreement uk' in resp.get_data(as_text=True)
    g.pop('_login_user', None)
    assert _login(app, other).get(f'/uk/agreements/signed/{sig.id}').status_code == 404


# ── Admin button ─────────────────────────────────────────────────────────────

def test_admin_list_shows_request_button(app, db_session, make_user, institutions, enforce,
                                         docs_pages):
    a, _b = institutions
    user = make_user('daria', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _grandfather(db_session, user, a, 'data')
    admin = make_user('adm', roles=('admin',))
    html = _login(app, admin).get('/uk/admin/users').get_data(as_text=True)
    assert f'/uk/admin/users/{user.id}/request-agreement' in html
    assert 'Запросити підпис' in html


def test_admin_request_gives_grandfathered_rights_14_days(app, db_session, make_user,
                                                         institutions, enforce, docs_pages):
    """Since 2026-12-14 the request no longer withdraws grandfathered rights at once:
    they keep working for 14 days (30 until the owner's change), then go if unsigned."""
    from datetime import datetime, timedelta
    from app.agreements.models import (AgreementDeadline, AgreementGrandfathered,
                                       AgreementInvite)
    a, _b = institutions
    user = make_user('daria', roles=('manager',))
    user.email = 'daria@example.com'
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _grandfather(db_session, user, a, 'data')
    admin = make_user('adm', roles=('admin',))
    g.pop('_login_user', None)
    with patch('app.utils.emails.send_email', return_value=True) as sent:
        resp = _login(app, admin).post(f'/uk/admin/users/{user.id}/request-agreement')
    assert resp.status_code == 302
    assert AgreementGrandfathered.query.count() == 1
    row = AgreementDeadline.query.one()
    assert row.keeps_rights and row.institution_id == a.id
    assert timedelta(days=13) < row.deadline - datetime.utcnow() <= timedelta(days=14)
    invite = AgreementInvite.query.one()
    assert invite.institution_ids == [a.id] and invite.invited_by_id == admin.id
    assert sent.call_args[0][1] == ['daria@example.com']
    body = sent.call_args[0][2]
    assert 'Парк А' in body and row.deadline.strftime('%d.%m.%Y') in body
    _fresh(user)
    assert user.manage_institution_ids('ct') == [a.id]


def test_manager_cannot_press_request(app, db_session, make_user, institutions, enforce,
                                      docs_pages):
    from app.agreements.models import AgreementGrandfathered
    a, _b = institutions
    user = make_user('daria', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _grandfather(db_session, user, a, 'data')
    mgr = make_user('mgr', roles=('manager',))
    _login(app, mgr).post(f'/uk/admin/users/{user.id}/request-agreement')
    assert AgreementGrandfathered.query.count() == 1


# ── Grandfather snapshot (scripts/init_agreements.py) ────────────────────────

def test_grandfather_snapshot_is_idempotent(db_session, make_user, institutions, enforce):
    from app.agreements import core
    from app.agreements.models import AgreementGrandfathered
    from app.models import User
    a, b = institutions
    m = make_user('m', roles=('manager',))
    v = make_user('v', roles=('pam_verifier',))
    make_user('adm', roles=('admin',))
    _link(m, a, can_view_ct=True, can_manage_ct=True)
    owners = {'ct': set(), 'pam': {b.id}}
    rows = core.grandfather_snapshot(User.query.all(), owners)
    assert sorted(rows) == sorted([(m.id, a.id, 'data'), (m.id, b.id, 'volunteer'),
                                   (v.id, b.id, 'volunteer')])
    for user_id, inst_id, kind in rows:
        db_session.add(AgreementGrandfathered(user_id=user_id, institution_id=inst_id, kind=kind))
    db_session.commit()
    assert core.grandfather_snapshot(User.query.all(), owners) == []


# ── Terms of use ─────────────────────────────────────────────────────────────

def test_terms_gate(app, db_session, make_user, docs_pages, monkeypatch):
    from app.agreements.models import AgreementSignature
    monkeypatch.setitem(app.config, 'TERMS_ACCEPTANCE_REQUIRED', True)
    user = make_user('u', roles=('viewer',))
    cl = _login(app, user)
    resp = cl.get('/uk/profile')
    assert resp.status_code == 302 and '/uk/agreements/terms' in resp.headers['Location']
    g.pop('_login_user', None)
    page = cl.get('/uk/agreements/terms').get_data(as_text=True)
    assert 'Текст terms-of-use uk' in page and 'Текст privacy-policy uk' in page
    g.pop('_login_user', None)
    assert cl.post('/uk/agreements/terms', data={'accept': 'yes'}).status_code == 302
    sig = AgreementSignature.query.filter_by(user_id=user.id, kind='terms').one()
    assert [d['slug'] for d in sig.documents] == ['terms-of-use', 'privacy-policy']
    g.pop('_login_user', None)
    assert cl.get('/uk/profile').status_code == 200


def test_terms_gate_off_and_admin(app, db_session, make_user, docs_pages, monkeypatch):
    user = make_user('u', roles=('viewer',))
    assert _login(app, user).get('/uk/profile').status_code == 200
    monkeypatch.setitem(app.config, 'TERMS_ACCEPTANCE_REQUIRED', True)
    g.pop('_login_user', None)
    admin = make_user('adm', roles=('admin',))
    assert _login(app, admin).get('/uk/profile').status_code == 200


def test_terms_gate_without_texts_is_open(app, db_session, make_user, monkeypatch):
    monkeypatch.setitem(app.config, 'TERMS_ACCEPTANCE_REQUIRED', True)
    user = make_user('u', roles=('viewer',))
    assert _login(app, user).get('/uk/profile').status_code == 200


def test_terms_gate_blocks_api_posts(app, db_session, make_user, docs_pages, monkeypatch):
    monkeypatch.setitem(app.config, 'TERMS_ACCEPTANCE_REQUIRED', True)
    user = make_user('u', roles=('viewer',))
    cl = _login(app, user)
    assert cl.post('/uk/profile', data={}).status_code == 403
    g.pop('_login_user', None)
    resp = cl.get('/uk/profile', headers={'Accept': 'application/json'})
    assert resp.status_code == 403


def test_registration_records_terms(app, client, db_session, docs_pages):
    from app.agreements.models import AgreementSignature
    from app.models import User
    data = {'first_name': 'Тарас', 'last_name': 'Шевченко', 'email': 'taras@example.com',
            'username': 'taras', 'password': 'parol12345', 'confirm_password': 'parol12345',
            'wants_ct': 'y', 'consent': 'y'}
    from app.extensions import limiter
    storage = getattr(limiter, '_storage', None)
    if storage is not None:
        storage.reset()
    with patch('app.utils.emails.send_email', return_value=True), \
         patch('app.utils.notifications.send_notification'):
        resp = client.post('/uk/register', data=data)
    assert resp.status_code == 302
    user = User.query.filter_by(username='taras').one()
    sig = AgreementSignature.query.filter_by(user_id=user.id, kind='terms').one()
    assert sig.typed_name == 'Тарас Шевченко'


def test_register_form_links_terms(app, client, db_session, docs_pages):
    html = client.get('/uk/register').get_data(as_text=True)
    assert '/uk/docs/terms-of-use' in html and '/uk/docs/privacy-policy' in html


def test_public_owner_query_reads_both_modules(app, monkeypatch):
    """The real query (no config hook) through each module's SQLAlchemy engine."""
    from sqlalchemy import create_engine, text
    from app.agreements import core
    engines = {}
    for module, key in (('ct', 'id'), ('pam', 'location_id')):  # real key names differ
        eng = create_engine('sqlite://')
        with eng.begin() as conn:
            conn.execute(text(f'CREATE TABLE locations ({key} INTEGER, visibility_level INTEGER)'))
            conn.execute(text('CREATE TABLE location_institutions (location_id INTEGER, '
                              'institution_id INTEGER)'))
            conn.execute(text('INSERT INTO locations VALUES (1, 0), (2, 2)'))
            conn.execute(text('INSERT INTO location_institutions VALUES (1, 7), (2, 8)'))
        engines[module] = eng
    monkeypatch.setattr('app.camera_traps.database.get_ct_engine', lambda: engines['ct'])
    monkeypatch.setattr('app.pam.utils.get_pam_engine', lambda: engines['pam'])
    assert core._query_public_owners('ct') == {7}
    assert core._query_public_owners('pam') == {7}


# ── Signing windows (2026-12-14) ─────────────────────────────────────────────

def _sync(user, days_later=0):
    from datetime import datetime, timedelta
    from app.agreements import core
    from app.extensions import db
    out = core.sync_windows([user], now=datetime.utcnow() + timedelta(days=days_later))
    db.session.commit()
    _fresh(user)
    return out


def test_new_right_gets_14_days_then_is_withdrawn(db_session, make_user, institutions,
                                                  enforce, docs_pages):
    from datetime import datetime, timedelta
    from app.agreements import core
    from app.agreements.models import AgreementDeadline
    a, _b = institutions
    user = make_user('newman', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _sync(user)
    row = AgreementDeadline.query.one()
    assert not row.keeps_rights
    assert timedelta(days=13) < row.deadline - datetime.utcnow() <= timedelta(days=14)
    st = core.state(user)
    assert a.id in st['to_sign'] and a.id in st['deadlines']
    assert user.manage_institution_ids('ct') == []
    _sync(user, days_later=10)                       # still inside the window
    assert AgreementDeadline.query.count() == 1
    assert _sync(user, days_later=15) == [(user.id, a.id)]
    link = user.institution_links[0]
    assert not (link.can_view_ct or link.can_manage_ct)
    assert AgreementDeadline.query.count() == 0
    assert core.state(user)['to_sign'] == {}


def test_signing_inside_window_keeps_rights(db_session, make_user, institutions, enforce,
                                            docs_pages):
    from app.agreements.models import AgreementDeadline
    a, _b = institutions
    user = make_user('quick', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _sync(user)
    _sign(db_session, user, 'data', [a.id])
    assert _sync(user, days_later=20) == []
    assert AgreementDeadline.query.count() == 0
    assert user.manage_institution_ids('ct') == [a.id]


def test_regrant_after_expiry_opens_new_window(db_session, make_user, institutions, enforce,
                                               docs_pages):
    from app.agreements import core
    from app.agreements.models import AgreementDeadline
    a, _b = institutions
    user = make_user('late', roles=('analyst',))
    _link(user, a, can_view_ct=True)
    _sync(user)
    _sync(user, days_later=15)
    assert AgreementDeadline.query.count() == 0
    user.institution_links[0].can_view_ct = True     # the admin grants again
    db_session.commit()
    _sync(user, days_later=15)
    assert AgreementDeadline.query.count() == 1
    assert a.id in core.state(user)['to_sign']


def test_grandfathered_rights_go_after_14_days_unsigned(db_session, make_user, institutions,
                                                       enforce, docs_pages):
    from app.agreements import core
    from app.agreements.models import AgreementGrandfathered
    a, _b = institutions
    user = make_user('old', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _grandfather(db_session, user, a, 'data')
    admin = make_user('adm', roles=('admin',))
    core.request_signature(user, admin)
    db_session.commit()
    _fresh(user)
    assert user.manage_institution_ids('ct') == [a.id]
    assert a.id in core.state(user)['to_sign']
    _sync(user, days_later=10)
    assert user.manage_institution_ids('ct') == [a.id]
    _sync(user, days_later=15)
    assert AgreementGrandfathered.query.count() == 0
    assert not user.institution_links[0].can_manage_ct
    assert core.state(user)['to_sign'] == {}


def test_role_only_need_expires_quietly_and_request_reopens(db_session, make_user, institutions,
                                                            enforce, docs_pages):
    """A verifier's need for a public-location owner has no flag to clear: the
    window closes as "expired", the role stays withheld, the banner stops."""
    from app.agreements import core
    from app.agreements.models import AgreementDeadline
    a, _b = institutions
    enforce['ct'].add(a.id)
    user = make_user('vera', roles=('ct_verifier',))
    _sync(user)
    assert a.id in core.state(user)['to_sign']
    _sync(user, days_later=15)
    row = AgreementDeadline.query.one()
    assert row.expired_at is not None
    st = core.state(user)
    assert st['to_sign'] == {} and a.id in st['expired']
    assert not user.has_role('ct_verifier')
    admin = make_user('adm', roles=('admin',))
    to_sign, deadline = core.request_signature(user, admin)
    db_session.commit()
    _fresh(user)
    assert to_sign == [a.id] and deadline is not None
    assert AgreementDeadline.query.one().expired_at is None


def test_banner_shows_deadline(app, db_session, make_user, institutions, enforce, docs_pages):
    a, _b = institutions
    user = make_user('bann', roles=('analyst',))
    _link(user, a, can_view_ct=True)
    g.pop('_login_user', None)
    html = _login(app, user).get('/uk/profile').get_data(as_text=True)
    assert 'Підпишіть до' in html


def test_cli_closes_windows(app, db_session, make_user, institutions, enforce, docs_pages):
    from app.agreements.models import AgreementDeadline
    a, _b = institutions
    user = make_user('cli', roles=('analyst',))
    _link(user, a, can_view_ct=True)
    result = app.test_cli_runner().invoke(args=['agreement-windows'])
    assert result.exit_code == 0, result.output
    assert AgreementDeadline.query.filter_by(user_id=user.id).count() == 1



def test_pam_hub_hides_verification_while_role_waits(app, db_session, make_user, institutions,
                                                    enforce, docs_pages):
    """A manager whose PAM verifier role waits for a signature does not see the
    verification cards: 'manager' alone no longer opens them (2026-12-14)."""
    a, _b = institutions
    enforce['pam'].add(a.id)
    user = make_user('mgrpam', roles=('manager',))
    g.pop('_login_user', None)
    cl = _login(app, user)
    assert '/uk/pam/verification/verify' not in cl.get('/uk/pam').get_data(as_text=True)
    assert cl.get('/uk/pam/verification/priorities').status_code in (302, 403)
    _sign(db_session, user, 'volunteer', [a.id])
    g.pop('_login_user', None)
    assert '/uk/pam/verification/verify' in cl.get('/uk/pam').get_data(as_text=True)


def test_manager_and_analyst_roles_wait_for_data_agreement(app, db_session, make_user,
                                                           institutions, enforce, docs_pages):
    """Unsigned: no manager/analyst role, no admin menu, no admin pages (2026-12-14)."""
    a, b = institutions
    user = make_user('waitmgr', roles=('manager',))
    _link(user, a, can_view_ct=True, can_manage_ct=True)
    _link(user, b, can_view_pam=True)
    _fresh(user)
    assert not user.has_role('manager') and not user.has_role('analyst')
    g.pop('_login_user', None)
    cl = _login(app, user)
    assert '/uk/admin/' not in cl.get('/uk/profile').get_data(as_text=True).split('<main')[0]
    g.pop('_login_user', None)
    assert cl.get('/uk/admin/users').status_code in (302, 403)
    _sign(db_session, user, 'data', [b.id])            # one institution is enough
    assert user.has_role('manager')
    assert user.manage_institution_ids('ct') == []     # Park A is still unsigned


def test_analyst_without_institutions_keeps_role(db_session, make_user, enforce, docs_pages):
    user = make_user('freeanalyst', roles=('analyst',))
    _fresh(user)
    assert user.has_role('analyst')


def test_pam_role_names_follow_withholding(db_session, make_user, institutions, enforce,
                                           docs_pages):
    from app.pam import access as pam_access
    a, _b = institutions
    enforce['pam'].add(a.id)
    user = make_user('pamv', roles=('pam_verifier',))
    _fresh(user)
    assert pam_access.role_names(user) == []
    _sign(db_session, user, 'volunteer', [a.id])
    assert pam_access.role_names(user) == ['pam_verifier']


def test_admin_list_agreement_filter_tags(app, db_session, make_user, institutions, enforce,
                                          docs_pages):
    """Rows carry data-agr for the «Угоди» filter (2026-12-14)."""
    import re
    a, b = institutions
    grand = make_user('grandf', roles=('manager',))
    _link(grand, a, can_view_ct=True, can_manage_ct=True)
    _grandfather(db_session, grand, a, 'data')
    waiting = make_user('waits', roles=('analyst',))
    _link(waiting, b, can_view_pam=True)
    signed = make_user('signs', roles=('analyst',))
    _link(signed, a, can_view_ct=True)
    _sign(db_session, signed, 'data', [a.id])
    plain = make_user('plainv', roles=('viewer',))
    admin = make_user('adm2', roles=('admin',))
    html = _login(app, admin).get('/uk/admin/users').get_data(as_text=True)
    assert 'id="filter-agreement"' in html

    def tags(user):
        m = re.search(r'data-search="%s [^"]*"(?:.|\n)*?data-agr="([^"]*)"' % user.username, html)
        return set(m.group(1).split('|'))
    assert tags(grand) == {'grandfathered'}
    assert tags(waiting) == {'pending'}
    assert tags(signed) == {'signed'}
    assert tags(plain) == {'none'}
