"""
Tests for SEC Phase 2 auth hardening:
  SEC-006 - rate-limit on /login (5/minute, POST only)
  SEC-008 - session.clear() before login_user (session fixation prevention)
  SEC-017 - failed login attempts logged as WARNING
"""

import logging
import pytest


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Reset in-memory rate limit counters before each test to prevent cross-test interference."""
    from app.extensions import limiter
    storage = getattr(limiter, '_storage', None)
    if storage is not None:
        try:
            storage.reset()
        except Exception:
            pass
    yield


def test_login_rate_limit_after_5_attempts(client):
    """Sixth POST to /login from same IP within one minute must return 429."""
    for _ in range(5):
        client.post('/uk/login', data={'username': 'x', 'password': 'x'})

    response = client.post('/uk/login', data={'username': 'x', 'password': 'x'})
    assert response.status_code == 429


def test_successful_login_clears_pre_login_session_data(client, make_user):
    """session.clear() on successful login removes all pre-login session keys."""
    make_user(username='alice', password='secret123')

    with client.session_transaction() as sess:
        sess['pre_login_key'] = 'should_be_gone'

    client.post('/uk/login', data={'username': 'alice', 'password': 'secret123'})

    with client.session_transaction() as sess:
        assert 'pre_login_key' not in sess


def test_failed_login_writes_warning_to_logger(client, caplog):
    """Failed login attempt emits a WARNING log entry containing username and IP."""
    with caplog.at_level(logging.WARNING, logger='app'):
        client.post('/uk/login', data={'username': 'nosuchuser', 'password': 'wrong'})

    assert any(
        'Failed login' in r.message and 'nosuchuser' in r.message
        for r in caplog.records
    )


def test_successful_login_still_works(client, make_user):
    """Smoke: valid credentials still produce a redirect (302), not 429 or 500."""
    make_user(username='validuser', password='correctpass')

    response = client.post(
        '/uk/login',
        data={'username': 'validuser', 'password': 'correctpass'},
        follow_redirects=False,
    )
    assert response.status_code == 302


# ── "Remember me" (10.12.2026): mobile browsers drop the session cookie ─────

def _set_cookies(response):
    return response.headers.getlist('Set-Cookie')


def test_login_form_remember_ticked_by_default(client):
    body = client.get('/uk/login').get_data(as_text=True)
    assert 'name="remember"' in body
    assert 'id="remember"' in body and 'checked' in body


def test_login_with_remember_sets_30_day_cookie(client, make_user, app):
    make_user(username='mobileuser', password='secret123')
    r = client.post('/uk/login', data={'username': 'mobileuser',
                                      'password': 'secret123', 'remember': 'y'})
    assert r.status_code == 302
    remember = [c for c in _set_cookies(r) if c.startswith('remember_token=')]
    assert remember, _set_cookies(r)
    assert 'HttpOnly' in remember[0]
    assert app.config['REMEMBER_COOKIE_DURATION'].days == 30


def test_login_without_remember_sets_no_cookie(client, make_user):
    make_user(username='shareduser', password='secret123')
    r = client.post('/uk/login', data={'username': 'shareduser',
                                      'password': 'secret123'})
    assert r.status_code == 302
    assert not any(c.startswith('remember_token=') for c in _set_cookies(r))


def test_remember_cookie_restores_login_after_session_lost(client, make_user):
    """The phone case: session cookie gone, remember cookie still there."""
    make_user(username='phoneuser', password='secret123')
    client.post('/uk/login', data={'username': 'phoneuser',
                                   'password': 'secret123', 'remember': 'y'})
    client.delete_cookie('session')
    r = client.get('/uk/profile', follow_redirects=False)
    assert r.status_code == 200


def test_remember_cookie_ignored_for_deactivated_user(client, make_user, db_session):
    user = make_user(username='goneuser', password='secret123')
    client.post('/uk/login', data={'username': 'goneuser',
                                   'password': 'secret123', 'remember': 'y'})
    client.delete_cookie('session')
    user.is_active = False
    db_session.commit()
    r = client.get('/uk/profile', follow_redirects=False)
    assert r.status_code == 302
