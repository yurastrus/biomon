"""
#31: personal /profile page -- password/login change + personal statistics.

Statistics (CT/PAM) are mocked -- here we test the profile logic, not real DB queries.
"""
from unittest.mock import patch

import pytest

from app.extensions import bcrypt

CT_STATS = {'series': 5, 'identifications': 12, 'animal_series': 4, 'species_count': 3,
            'top_species': [{'name': 'Лисиця', 'count': 4}]}
PAM_STATS = {'verifications': 7, 'positive': 5, 'positive_rate': 71.4, 'species_count': 2,
             'top_species': [{'name': 'Зозуля', 'count': 3}, {'name': 'Вивільга', 'count': 2}]}


@pytest.fixture
def stats_patched():
    with patch('app.camera_traps.utils.get_user_ct_stats', return_value=CT_STATS), \
         patch('app.pam.utils.get_user_pam_stats', return_value=PAM_STATS):
        yield


def test_profile_requires_login(client):
    resp = client.get('/uk/profile')
    assert resp.status_code in (302, 401)


def test_profile_get_renders_username_and_stats(auth_client, db_session, stats_patched):
    cl = auth_client(role='viewer', username='profuser')
    resp = cl.get('/uk/profile')
    assert resp.status_code == 200
    assert b'profuser' in resp.data


def test_profile_renders_top_species_for_both_modules(auth_client, db_session, stats_patched):
    """The PAM block shows a top-species list just like the camera-traps one."""
    cl = auth_client(role='viewer', username='topuser')
    resp = cl.get('/uk/profile')
    assert resp.status_code == 200
    body = resp.data.decode('utf-8')
    assert 'Лисиця' in body          # CT top species
    assert 'Зозуля' in body          # PAM top species
    assert 'Вивільга' in body


def test_profile_passes_language_to_pam_stats(auth_client, db_session):
    """PAM stats must be localised like CT stats (species names come from the DB)."""
    with patch('app.camera_traps.utils.get_user_ct_stats', return_value=CT_STATS),          patch('app.pam.utils.get_user_pam_stats', return_value=PAM_STATS) as pam_mock:
        cl = auth_client(role='viewer', username='languser')
        resp = cl.get('/en/profile')
    assert resp.status_code == 200
    assert pam_mock.call_args.kwargs.get('lang') == 'en'


def test_password_change_success(auth_client, db_session, stats_patched):
    from app.models import User
    cl = auth_client(role='viewer', username='pwuser')          # password 'pass'
    resp = cl.post('/uk/profile', data={
        'current_password': 'pass',
        'new_password': 'newpass123',
        'confirm_password': 'newpass123',
        'submit_password': 'Змінити пароль',
    })
    assert resp.status_code in (302, 303)
    u = User.query.filter_by(username='pwuser').first()
    assert bcrypt.check_password_hash(u.password_hash, 'newpass123')


def test_password_change_wrong_current_rejected(auth_client, db_session, stats_patched):
    from app.models import User
    cl = auth_client(role='viewer', username='pwuser2')
    resp = cl.post('/uk/profile', data={
        'current_password': 'WRONG',
        'new_password': 'newpass123',
        'confirm_password': 'newpass123',
        'submit_password': 'Змінити пароль',
    })
    assert resp.status_code == 200                              # no redirect
    u = User.query.filter_by(username='pwuser2').first()
    assert bcrypt.check_password_hash(u.password_hash, 'pass')  # unchanged


def test_password_change_weak_rejected(auth_client, db_session, stats_patched):
    from app.models import User
    cl = auth_client(role='viewer', username='pwuser3')
    resp = cl.post('/uk/profile', data={
        'current_password': 'pass',
        'new_password': 'short1',                               # < 8, policy #27
        'confirm_password': 'short1',
        'submit_password': 'Змінити пароль',
    })
    assert resp.status_code == 200
    u = User.query.filter_by(username='pwuser3').first()
    assert bcrypt.check_password_hash(u.password_hash, 'pass')  # unchanged


def test_password_change_mismatch_rejected(auth_client, db_session, stats_patched):
    from app.models import User
    cl = auth_client(role='viewer', username='pwuser4')
    resp = cl.post('/uk/profile', data={
        'current_password': 'pass',
        'new_password': 'newpass123',
        'confirm_password': 'different123',
        'submit_password': 'Змінити пароль',
    })
    assert resp.status_code == 200
    u = User.query.filter_by(username='pwuser4').first()
    assert bcrypt.check_password_hash(u.password_hash, 'pass')


def test_username_change_success(auth_client, db_session, stats_patched):
    from app.models import User
    cl = auth_client(role='viewer', username='oldname')
    resp = cl.post('/uk/profile', data={
        'new_username': 'newname',
        'submit_username': 'Змінити логін',
    })
    assert resp.status_code in (302, 303)
    assert User.query.filter_by(username='newname').first() is not None
    assert User.query.filter_by(username='oldname').first() is None


def test_username_change_duplicate_rejected(auth_client, db_session, make_user, stats_patched):
    from app.models import User
    make_user(username='taken', roles=('viewer',))
    cl = auth_client(role='viewer', username='wants_taken')
    resp = cl.post('/uk/profile', data={
        'new_username': 'taken',
        'submit_username': 'Змінити логін',
    })
    assert resp.status_code == 200                              # rejected
    assert User.query.filter_by(username='wants_taken').first() is not None
