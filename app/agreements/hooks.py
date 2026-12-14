# SPDX-License-Identifier: AGPL-3.0-only
"""App-level hooks: the terms gate and the "rights wait for a signature" banner."""
import time

from flask import abort, current_app, g, redirect, request, url_for
from flask_login import current_user

from . import core

#: Endpoints reachable while the terms are not accepted yet.
_GATE_OPEN_ENDPOINTS = {
    'main.logout', 'main.csp_report', 'main.root', 'docs.page', 'docs.media',
}


def _gate_open(endpoint):
    if not endpoint:
        return True
    if endpoint == 'static' or endpoint.endswith('.static'):
        return True
    if endpoint.startswith('agreements.'):
        return True
    return endpoint in _GATE_OPEN_ENDPOINTS


#: user id -> monotonic time of the last window sync (per process).
_last_sync = {}
SYNC_EVERY = 300  # seconds


def _sync_current_user():
    """Open and close this person's signing windows, at most every few minutes.

    Runs at the start of a request, before anything else is in the session, so
    the commit carries only the window changes.
    """
    user = current_user
    if not getattr(user, 'is_authenticated', False) or not core.enforced() \
            or core.is_admin(user):
        return
    now = time.monotonic()
    # Tests reuse user ids across fresh databases: no throttling there.
    if not current_app.config.get('TESTING'):
        if now - _last_sync.get(user.id, -SYNC_EVERY) < SYNC_EVERY:
            return
        _last_sync[user.id] = now
    from app.extensions import db
    try:
        withdrawn = core.sync_windows([user])
        db.session.commit()
        if withdrawn:
            current_app.logger.info('agreements: window closed unsigned, rights withdrawn %s',
                                    withdrawn)
    except Exception as e:
        db.session.rollback()
        current_app.logger.warning('agreements: window sync failed for user_id=%s: %s',
                                   getattr(user, 'id', None), e)
    finally:
        core.forget(user)


def init_app(app):
    @app.before_request
    def _agreement_windows():
        if request.endpoint and (request.endpoint == 'static'
                                 or request.endpoint.endswith('.static')):
            return None
        _sync_current_user()
        return None

    @app.before_request
    def _terms_gate():
        if not core.terms_gate_enabled():
            return None
        if _gate_open(request.endpoint):
            return None
        if not core.must_accept_terms(current_user):
            return None
        lang = (request.view_args or {}).get('lang_code') or getattr(g, 'lang_code', None)
        lang = lang if lang in ('uk', 'en') else 'uk'
        wants_json = (request.accept_mimetypes.best == 'application/json'
                      or request.headers.get('X-Requested-With') == 'XMLHttpRequest')
        if request.method == 'GET' and not wants_json:
            return redirect(url_for('agreements.terms', lang_code=lang,
                                    next=request.full_path.rstrip('?')))
        abort(403)

    @app.context_processor
    def _agreements_context():
        def pending_count():
            try:
                if not getattr(current_user, 'is_authenticated', False):
                    return 0
                return len(core.state(current_user)['to_sign'])
            except Exception:
                return 0
        def pending_deadline():
            try:
                if not getattr(current_user, 'is_authenticated', False):
                    return None
                deadlines = core.state(current_user)['deadlines']
                return min(deadlines.values()) if deadlines else None
            except Exception:
                return None
        def terms_available():
            try:
                return core.kind_available(core.KIND_TERMS)
            except Exception:
                return False
        return {'agreements_pending_count': pending_count,
                'agreements_pending_deadline': pending_deadline,
                'agreements_terms_available': terms_available}
