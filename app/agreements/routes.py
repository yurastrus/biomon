# SPDX-License-Identifier: AGPL-3.0-only
"""Pages: accept the terms, sign the per-institution agreements, view a signature."""
from flask import (abort, current_app, flash, g, redirect, render_template, request,
                   url_for)
from flask_babel import gettext as _
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Institution
from app.utils.utils import is_safe_url

from . import agreements_bp, core
from .models import AgreementSignature


def _lang():
    return getattr(g, 'lang_code', 'uk') or 'uk'


def _render_markdown(body):
    from app.docs.rendering import render
    return render(body, lambda slug: url_for('docs.page', slug=slug))


def _next_url(default_endpoint='main.index'):
    nxt = request.values.get('next')
    if nxt and is_safe_url(nxt) and '/agreements/' not in nxt:
        return nxt
    return url_for(default_endpoint, lang_code=_lang())


def _signature(kind, institution_ids, documents, typed_name, lang):
    names = []
    if institution_ids:
        by_id = {i.id: i for i in Institution.query.filter(
            Institution.id.in_(institution_ids)).all()}
        names = [by_id[i].label(lang) if i in by_id else str(i) for i in institution_ids]
    return AgreementSignature(
        user_id=current_user.id, kind=kind,
        institution_ids=list(institution_ids), institution_names=names,
        documents=[{'slug': d['slug'], 'lang': d['lang'], 'revision_id': d['revision_id']}
                   for d in documents],
        typed_name=(typed_name or '').strip()[:200] or None,
        ip_address=(request.remote_addr or '')[:45] or None,
        user_agent=(request.user_agent.string or '')[:255] or None,
    )


def record_terms_acceptance(user, lang, typed_name=None):
    """Store the terms acceptance of ``user`` (registration form). No commit.

    Returns the signature, or None when the texts are not on the site yet.
    """
    docs = core.documents(core.KIND_TERMS, lang)
    if docs is None:
        return None
    sig = AgreementSignature(
        user_id=user.id, kind=core.KIND_TERMS, institution_ids=[], institution_names=[],
        documents=[{'slug': d['slug'], 'lang': d['lang'], 'revision_id': d['revision_id']}
                   for d in docs],
        typed_name=typed_name,
        ip_address=(request.remote_addr or '')[:45] or None,
        user_agent=(request.user_agent.string or '')[:255] or None,
    )
    db.session.add(sig)
    return sig


# ── Terms of use ─────────────────────────────────────────────────────────────

@agreements_bp.route('/<lang_code>/agreements/terms', methods=['GET', 'POST'])
@login_required
def terms():
    lang = _lang()
    docs = core.documents(core.KIND_TERMS, lang)
    if docs is None:
        flash(_('Текст умов користування ще не опубліковано.'), 'info')
        return redirect(_next_url())
    accepted = core.has_accepted_terms(current_user)

    if request.method == 'POST' and not accepted:
        if request.form.get('accept') != 'yes':
            flash(_('Щоб продовжити, позначте, що ви погоджуєтеся з умовами.'), 'danger')
        else:
            db.session.add(_signature(core.KIND_TERMS, [], docs, current_user.full_name, lang))
            db.session.commit()
            core.forget(current_user)
            current_app.logger.info('agreements: terms accepted by user_id=%s', current_user.id)
            flash(_('Дякуємо! Умови прийнято.'), 'success')
            return redirect(_next_url())

    return render_template('agreements/terms.html', docs=[
        dict(d, html=_render_markdown(d['body'])) for d in docs],
        accepted=accepted, next=request.values.get('next', ''))


# ── Per-institution agreements ───────────────────────────────────────────────

KIND_ORDER = (core.KIND_DATA, core.KIND_VOLUNTEER)


def _pending_groups(lang):
    """``[(kind, [Institution...], documents|None)]`` for the current user."""
    pending = core.state(current_user)['pending']
    if not pending:
        return []
    insts = {i.id: i for i in Institution.query.filter(
        Institution.id.in_(list(pending))).all()}
    groups = []
    for kind in KIND_ORDER:
        ids = sorted((i for i, k in pending.items() if k == kind),
                     key=lambda i: (insts[i].label(lang).casefold() if i in insts else str(i)))
        if ids:
            groups.append((kind, [insts[i] for i in ids if i in insts],
                           core.documents(kind, lang)))
    return groups


def _snapshot(groups):
    return ';'.join(f"{kind}:{','.join(str(i.id) for i in insts)}"
                    for kind, insts, _docs in groups)


@agreements_bp.route('/<lang_code>/agreements/sign', methods=['GET', 'POST'])
@login_required
def sign():
    lang = _lang()
    groups = _pending_groups(lang)
    if not groups:
        if request.method == 'GET':
            flash(_('Усі потрібні угоди вже підписано.'), 'info')
        return redirect(_next_url('main.profile'))

    if request.method == 'POST':
        typed = (request.form.get('typed_name') or '').strip()
        errors = []
        if request.form.get('snapshot') != _snapshot(groups):
            errors.append(_('Перелік установ змінився, поки сторінка була відкрита. '
                            'Перегляньте його ще раз.'))
        if len(typed) < 3:
            errors.append(_("Впишіть своє ім'я та прізвище."))
        for kind, _insts, docs in groups:
            if docs is None:
                errors.append(_('Текст угоди ще не опубліковано. Зверніться до адміністратора.'))
            elif request.form.get(f'accept_{kind}') != 'yes':
                errors.append(_('Позначте згоду з кожною угодою на сторінці.'))
        if errors:
            for msg in dict.fromkeys(errors):
                flash(msg, 'danger')
        else:
            for kind, insts, docs in groups:
                db.session.add(_signature(kind, [i.id for i in insts], docs, typed, lang))
            db.session.commit()
            core.forget(current_user)
            current_app.logger.info(
                'agreements: user_id=%s signed %s', current_user.id,
                {k: [i.id for i in insts] for k, insts, _d in groups})
            flash(_('Угоду підписано. Відповідні права вже діють.'), 'success')
            return redirect(_next_url('main.profile'))

    return render_template(
        'agreements/sign.html',
        groups=[(kind, insts, [dict(d, html=_render_markdown(d['body'])) for d in docs]
                 if docs else None) for kind, insts, docs in groups],
        snapshot=_snapshot(groups), next=request.values.get('next', ''),
        default_name=current_user.full_name if current_user.full_name != current_user.username
        else '')


# ── A signed agreement, as it was shown ──────────────────────────────────────

@agreements_bp.route('/<lang_code>/agreements/signed/<int:sig_id>')
@login_required
def signed(sig_id):
    sig = db.session.get(AgreementSignature, sig_id)
    if sig is None:
        abort(404)
    if sig.user_id != current_user.id and not current_user.has_role('admin'):
        abort(404)
    from app.docs.models import DocRevision
    texts = []
    for d in sig.documents or []:
        rev = db.session.get(DocRevision, d.get('revision_id')) if d.get('revision_id') else None
        texts.append({'slug': d.get('slug'), 'lang': d.get('lang'),
                      'title': rev.title if rev else d.get('slug'),
                      'html': _render_markdown(rev.body) if rev and rev.body else None})
    return render_template('agreements/signed.html', sig=sig, texts=texts)
