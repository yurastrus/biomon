# SPDX-License-Identifier: AGPL-3.0-only
"""App-level hooks: the terms gate and the "rights wait for a signature" banner."""
from flask import abort, g, redirect, request, url_for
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


def init_app(app):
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
                return len(core.state(current_user)['pending'])
            except Exception:
                return 0
        def terms_available():
            try:
                return core.kind_available(core.KIND_TERMS)
            except Exception:
                return False
        return {'agreements_pending_count': pending_count,
                'agreements_terms_available': terms_available}
