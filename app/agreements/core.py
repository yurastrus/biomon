# SPDX-License-Identifier: AGPL-3.0-only
"""Who must sign what, and which rights wait for a signature.

The rule, in one place:

* Every institution a person holds rights in needs a signed agreement for that
  institution. Holders of the ``analyst`` role (``manager`` implies it) need the
  **data user agreement**; everybody else the **volunteer verifier agreement**.
  A data signature also covers the volunteer level.
* A verifier also needs the volunteer agreement for every institution that owns
  a *public* location in their module: the photos and recordings they verify
  there belong to that institution.
* A need is **covered** by a signature of a high enough level, or by a
  grandfathered row (rights that existed when the mechanism went live, until
  the admin presses "request signature").
* An uncovered institution is **withheld**: the ``User`` access helpers leave it
  out, so camera traps and PAM stop granting anything there. If an owner of a
  public location is withheld, the verifier role of that module is withheld too.
* **Roles** (2026-12-14): ``manager`` and ``analyst`` are withheld too while
  the person has institution rights needing the data agreement and not one of
  them is covered. Until they sign, those roles open nothing (admin menu,
  manager pages, analyst pages). Someone with no institution rights has nothing
  to sign and keeps the role. See :func:`withheld_roles`.
* **Deadlines** (2026-12-14): an uncovered need gets a signing window of
  ``GRANT_WINDOW_DAYS`` (14). Unsigned when it closes, the grant is withdrawn:
  the institution's flags are cleared, and the banner stops asking. The admin
  must grant again, which opens a new window. "Request signature" on
  grandfathered rights opens ``INVITE_WINDOW_DAYS`` (14) during which they keep
  working, then the same happens. See :func:`sync_windows`.

Nothing is withheld for admins, nor when ``AGREEMENTS_ENFORCED`` is false (the
test configuration), nor for a kind whose text is not on the site yet: a right
that nobody could ever sign for would simply be lost (see :func:`available_kinds`).
"""
import time
from datetime import datetime, timedelta

from flask import current_app, has_app_context, has_request_context, request

from app.extensions import db

KIND_TERMS = 'terms'
KIND_VOLUNTEER = 'volunteer'
KIND_DATA = 'data'
KINDS = (KIND_TERMS, KIND_VOLUNTEER, KIND_DATA)
#: Institution-level kinds, weakest first. A higher rank covers a lower one.
RANK = {KIND_VOLUNTEER: 1, KIND_DATA: 2}

#: Docs pages that hold the text of each kind (topic "general", locked).
DOC_SLUGS = {
    KIND_TERMS: ('terms-of-use', 'privacy-policy'),
    KIND_VOLUNTEER: ('volunteer-verifier-agreement',),
    KIND_DATA: ('data-user-agreement',),
}

MODULES = ('ct', 'pam')
VERIFIER_ROLE = {'ct': 'ct_verifier', 'pam': 'pam_verifier'}

#: Same hierarchy as User.has_role; kept here so the raw (unwithheld) roles can
#: be computed without calling has_role, which itself consults this module.
ROLE_HIERARCHY = {
    'manager': ('pam_verifier', 'ct_verifier', 'analyst', 'viewer'),
    'pam_verifier': ('viewer',),
    'ct_verifier': ('viewer',),
    'analyst': ('ct_verifier', 'viewer'),
}

PUBLIC_OWNERS_TTL = 300  # seconds

#: Days to sign a right granted without a signature.
GRANT_WINDOW_DAYS = 14
#: Days grandfathered rights keep working after the admin asks for a signature.
INVITE_WINDOW_DAYS = 14  # was 30 until the owner's change on 2026-12-14


def _window_days(key, default):
    if has_app_context():
        return int(current_app.config.get(key, default))
    return default


def _utcnow():
    return datetime.utcnow()


def enforced():
    """True when rights really wait for signatures (production default)."""
    if not has_app_context():
        return False
    return bool(current_app.config.get('AGREEMENTS_ENFORCED', True))


def terms_gate_enabled():
    """True when every signed-in user must accept the terms before using the site."""
    if not has_app_context():
        return False
    return bool(current_app.config.get('TERMS_ACCEPTANCE_REQUIRED', False))


def raw_roles(user):
    """Role names of ``user`` expanded through the hierarchy, nothing withheld."""
    base = {r.name for r in (getattr(user, 'roles', None) or [])}
    out = set(base)
    for name in base:
        out.update(ROLE_HIERARCHY.get(name, ()))
    return out


def is_admin(user):
    return 'admin' in {r.name for r in (getattr(user, 'roles', None) or [])}


# ── Owners of public locations (from ct_db / pam_db) ─────────────────────────

_public_owner_cache = {}


def _query_public_owners(module):
    """Institution ids owning at least one public location in ``module``."""
    key = 'id' if module == 'ct' else 'location_id'  # pam_db names the key location_id
    sql = ('SELECT DISTINCT li.institution_id FROM location_institutions li '
           f'JOIN locations l ON l.{key} = li.location_id WHERE l.visibility_level = 0')
    from sqlalchemy import text
    if module == 'ct':
        from app.camera_traps.database import get_ct_engine
        engine = get_ct_engine()
    else:
        from app.pam.utils import get_pam_engine
        engine = get_pam_engine()
    with engine.connect() as conn:
        return {int(r[0]) for r in conn.execute(text(sql)) if r[0] is not None}


def public_owner_ids(module):
    """Cached :func:`_query_public_owners`; an unreachable DB yields an empty set.

    Fail-open on purpose: the module database being down must not lock every
    verifier out of everything else. The failure is logged.
    """
    provider = current_app.config.get('AGREEMENTS_PUBLIC_OWNERS') if has_app_context() else None
    if provider is not None:  # tests inject {module: {ids}} or a callable
        value = provider(module) if callable(provider) else provider.get(module, ())
        return {int(i) for i in value}
    hit = _public_owner_cache.get(module)
    now = time.monotonic()
    if hit and now - hit[0] < PUBLIC_OWNERS_TTL:
        return hit[1]
    try:
        ids = _query_public_owners(module)
    except Exception as e:  # pragma: no cover - depends on live DBs
        if has_app_context():
            current_app.logger.warning('agreements: public owners of %s unavailable: %s',
                                       module, e)
        ids = hit[1] if hit else set()
    _public_owner_cache[module] = (now, ids)
    return ids


def clear_public_owner_cache():
    _public_owner_cache.clear()


# ── Needs, coverage, withheld ────────────────────────────────────────────────

def link_has_rights(link):
    return bool(link.can_view_ct or link.can_view_pam or link.can_export_ct
                or link.can_export_pam or link.can_manage_ct or link.can_manage_pam)


def needs(user, roles=None, public_owners=None):
    """``{institution_id: kind}`` this person must have signed for.

    ``public_owners`` (``{module: set}``) may be passed to evaluate many users
    against one lookup (the admin list).
    """
    if user is None or is_admin(user):
        return {}
    roles = raw_roles(user) if roles is None else roles
    link_kind = KIND_DATA if 'analyst' in roles else KIND_VOLUNTEER
    out = {}
    for link in getattr(user, 'institution_links', None) or []:
        if link.institution_id is not None and link_has_rights(link):
            out[int(link.institution_id)] = link_kind
    for module in MODULES:
        if VERIFIER_ROLE[module] in roles:
            owners = (public_owners or {}).get(module) if public_owners is not None \
                else public_owner_ids(module)
            for inst_id in owners or ():
                out.setdefault(int(inst_id), KIND_VOLUNTEER)
    return out


def coverage_rows(user_ids):
    """Signatures and grandfathered rows for many users: two queries in total."""
    from .models import AgreementSignature, AgreementGrandfathered
    ids = list(user_ids)
    sigs, grand = {}, {}
    if not ids:
        return sigs, grand
    for s in AgreementSignature.query.filter(AgreementSignature.user_id.in_(ids)).all():
        sigs.setdefault(s.user_id, []).append(s)
    for g in AgreementGrandfathered.query.filter(AgreementGrandfathered.user_id.in_(ids)).all():
        grand.setdefault(g.user_id, []).append(g)
    return sigs, grand


def covered_level(institution_id, signatures, grandfathered):
    """Highest rank covering ``institution_id``: (rank, source) or (0, None)."""
    best, source = 0, None
    for s in signatures:
        if s.kind in RANK and s.covers(institution_id) and RANK[s.kind] > best:
            best, source = RANK[s.kind], 'signed'
    for g in grandfathered:
        if g.institution_id == int(institution_id) and RANK.get(g.kind, 0) > best:
            best, source = RANK[g.kind], 'grandfathered'
    return best, source


def evaluate(user, signatures, grandfathered, roles=None, public_owners=None,
             available=None, deadlines=None):
    """Full state of one person. Pure: everything comes in as arguments.

    ``available`` is the set of kinds whose text exists (None = all). A need of
    an unavailable kind is never pending.

    Returns a dict with ``needs``, ``pending`` ({inst: kind} not covered),
    ``grandfathered`` (inst ids covered only by a grandfathered row),
    ``withheld_modules`` (modules whose verifier role is withheld), and, from
    ``deadlines`` (AgreementDeadline rows): ``to_sign`` ({inst: kind} the person
    is asked to sign now: pending without an expired window, plus grandfathered
    rights whose request window is open), ``deadlines`` ({inst: datetime}) and
    ``expired`` (inst ids whose window closed: still withheld, no longer asked).
    """
    roles = raw_roles(user) if roles is None else roles
    need = needs(user, roles=roles, public_owners=public_owners)
    pending, grand_only = {}, set()
    for inst_id, kind in need.items():
        rank, source = covered_level(inst_id, signatures, grandfathered)
        if rank < RANK[kind]:
            if available is None or kind in available:
                pending[inst_id] = kind
        elif source == 'grandfathered':
            grand_only.add(inst_id)
    withheld_modules = set()
    for module in MODULES:
        if VERIFIER_ROLE[module] not in roles:
            continue
        owners = (public_owners or {}).get(module, set()) if public_owners is not None \
            else public_owner_ids(module)
        # Verifying public locations needs only the volunteer level. An owner
        # whose need was raised to "data" (the person is also an analyst) does
        # not take the verifier role away while a volunteer signature covers it.
        for inst_id in owners or ():
            if int(inst_id) not in pending:
                continue
            rank, _source = covered_level(inst_id, signatures, grandfathered)
            if rank < RANK[KIND_VOLUNTEER]:
                withheld_modules.add(module)
                break
    data_needs = [i for i, k in need.items() if k == KIND_DATA]
    withheld_roles = set()
    if data_needs and all(i in pending for i in data_needs):
        withheld_roles = {'manager', 'analyst'}
    open_rows = {d.institution_id: d for d in (deadlines or ()) if d.expired_at is None}
    expired = {d.institution_id for d in (deadlines or ()) if d.expired_at is not None}
    to_sign = {i: k for i, k in pending.items() if i not in expired}
    for inst_id in grand_only:
        row = open_rows.get(inst_id)
        if row is not None and row.keeps_rights:
            to_sign[inst_id] = need[inst_id]
    return {'needs': need, 'pending': pending, 'grandfathered': grand_only,
            'withheld_modules': withheld_modules, 'withheld_roles': withheld_roles,
            'to_sign': to_sign,
            'deadlines': {i: open_rows[i].deadline for i in to_sign if i in open_rows},
            'expired': expired & set(pending)}


def _empty_state():
    return {'needs': {}, 'pending': {}, 'grandfathered': set(), 'withheld_modules': set(),
            'withheld_roles': set(), 'to_sign': {}, 'deadlines': {}, 'expired': set()}


def deadline_rows(user_ids):
    """``{user_id: [AgreementDeadline]}`` for many users in one query."""
    from .models import AgreementDeadline
    ids = list(user_ids)
    out = {}
    if not ids:
        return out
    for d in AgreementDeadline.query.filter(AgreementDeadline.user_id.in_(ids)).all():
        out.setdefault(d.user_id, []).append(d)
    return out


_CACHE_ATTR = '_agreements_state'


def _cache_token():
    """Identity of the current request: a cached value is valid only inside it."""
    if has_request_context():
        return id(request._get_current_object())
    return None


def _cached(user, attr):
    hit = getattr(user, attr, None)
    if hit is not None and hit[0] == _cache_token():
        return hit[1]
    return None


def _store(user, attr, value):
    try:
        setattr(user, attr, (_cache_token(), value))
    except Exception:
        pass


def state(user):
    """:func:`evaluate` for one user, cached on the user object.

    The current user is loaded once per request, so the cache lives exactly one
    request. Call :func:`forget` after changing signatures or rights mid-request.
    """
    if user is None or not getattr(user, 'id', None):
        return _empty_state()
    cached = _cached(user, _CACHE_ATTR)
    if cached is not None:
        return cached
    if not enforced() or is_admin(user):
        result = _empty_state()
    else:
        roles = raw_roles(user)
        has_links = any(link_has_rights(l) for l in (user.institution_links or []))
        if not has_links and not (roles & set(VERIFIER_ROLE.values())):
            result = _empty_state()
        else:
            sigs, grand = coverage_rows([user.id])
            result = evaluate(user, sigs.get(user.id, []), grand.get(user.id, []),
                              roles=roles, available=available_kinds(),
                              deadlines=deadline_rows([user.id]).get(user.id, []))
    _store(user, _CACHE_ATTR, result)
    return result


def forget(user):
    for attr in (_CACHE_ATTR, '_agreements_terms'):
        if user is not None and hasattr(user, attr):
            try:
                delattr(user, attr)
            except Exception:
                pass


def withheld_institution_ids(user):
    return set(state(user)['pending'])


def withheld_verifier_roles(user):
    return {VERIFIER_ROLE[m] for m in state(user)['withheld_modules']}


def withheld_roles(user):
    """Base roles (``manager``, ``analyst``) that wait for the data agreement."""
    return set(state(user).get('withheld_roles', ()))


# ── Terms of use ─────────────────────────────────────────────────────────────

def has_accepted_terms(user):
    from .models import AgreementSignature
    cached = _cached(user, '_agreements_terms')
    if cached is not None:
        return cached
    ok = db.session.query(AgreementSignature.id).filter_by(
        user_id=user.id, kind=KIND_TERMS).first() is not None
    _store(user, '_agreements_terms', ok)
    return ok


def must_accept_terms(user):
    """True when the terms gate applies to this signed-in user right now."""
    if not terms_gate_enabled() or user is None or not getattr(user, 'is_authenticated', False):
        return False
    if is_admin(user) or not kind_available(KIND_TERMS):
        return False
    return not has_accepted_terms(user)


# ── Agreement texts (docs pages) ─────────────────────────────────────────────

def _current_revision(page, lang):
    from app.docs.models import DocRevision
    return (DocRevision.query
            .filter(DocRevision.page_id == page.id, DocRevision.lang == lang,
                    DocRevision.action.in_(DocRevision.CONTENT_ACTIONS))
            .order_by(DocRevision.id.desc()).first())


def documents(kind, lang):
    """The texts of ``kind`` in ``lang`` (Ukrainian fallback), or None if missing.

    Each item: ``{'slug', 'lang', 'title', 'body', 'revision_id'}``. A page must
    exist for every slug of the kind; otherwise nothing can be signed.
    """
    from app.docs.models import DocPage
    out = []
    for slug in DOC_SLUGS[kind]:
        page = DocPage.query.filter_by(slug=slug).first()
        if page is None:
            return None
        tr = page.translation(lang)
        if tr is None or not (tr.body or '').strip():
            return None
        rev = _current_revision(page, tr.lang)
        out.append({'slug': slug, 'lang': tr.lang, 'title': tr.title, 'body': tr.body,
                    'revision_id': rev.id if rev else None})
    return out


_available_cache = {}
AVAILABLE_TTL = 60  # seconds


def _query_available_kinds():
    from app.docs.models import DocPage
    slugs = {s for group in DOC_SLUGS.values() for s in group}
    present = {p.slug for p in DocPage.query.filter(DocPage.slug.in_(slugs)).all()}
    return {kind for kind, group in DOC_SLUGS.items() if all(s in present for s in group)}


def available_kinds():
    """Kinds whose text exists on the site, cached for a minute per process."""
    if has_app_context() and current_app.config.get('TESTING'):
        try:
            return _query_available_kinds()
        except Exception:
            return set()
    hit = _available_cache.get('kinds')
    now = time.monotonic()
    if hit and now - hit[0] < AVAILABLE_TTL:
        return hit[1]
    try:
        kinds = _query_available_kinds()
    except Exception:
        kinds = hit[1] if hit else set()
    _available_cache['kinds'] = (now, kinds)
    return kinds


def clear_available_cache():
    _available_cache.clear()


def kind_available(kind):
    """True when the text of ``kind`` exists (any language)."""
    return kind in available_kinds()


# ── Admin user list ──────────────────────────────────────────────────────────

def admin_states(users):
    """Per-user agreement state for the admin list: a handful of queries in total.

    ``{user_id: {'pending': [ids], 'grandfathered': [ids], 'signed': [ids],
    'expired': [ids], 'deadlines': {id: datetime}, 'last_invite': datetime|None}}``.
    ``pending`` lists what the person is asked to sign now (with a deadline),
    ``grandfathered`` rights that still work without one. Empty dict when
    enforcement is off.
    """
    from .models import AgreementInvite
    users = list(users)
    if not enforced() or not users:
        return {}
    owners = {m: public_owner_ids(m) for m in MODULES}
    available = available_kinds()
    sigs, grand = coverage_rows([u.id for u in users])
    windows = deadline_rows([u.id for u in users])
    invites = {}
    for inv in (AgreementInvite.query
                .filter(AgreementInvite.user_id.in_([u.id for u in users]))
                .order_by(AgreementInvite.invited_at).all()):
        invites[inv.user_id] = inv.invited_at
    out = {}
    for user in users:
        if is_admin(user):
            continue
        st = evaluate(user, sigs.get(user.id, []), grand.get(user.id, []),
                      public_owners=owners, available=available,
                      deadlines=windows.get(user.id, []))
        if not st['needs']:
            continue
        out[user.id] = {
            'pending': sorted(st['to_sign']),
            'grandfathered': sorted(st['grandfathered'] - set(st['to_sign'])),
            'signed': sorted(set(st['needs']) - set(st['pending']) - st['grandfathered']),
            'expired': sorted(st['expired']),
            'deadlines': st['deadlines'],
            'last_invite': invites.get(user.id),
        }
    return out


# ── Grandfathering and requests ──────────────────────────────────────────────

def grandfather_snapshot(users, public_owners):
    """Rows to insert so today's rights keep working: ``[(user_id, inst_id, kind)]``.

    Skips needs already covered by a signature or an existing grandfathered row.
    """
    users = list(users)
    sigs, grand = coverage_rows([u.id for u in users])
    rows = []
    for user in users:
        st = evaluate(user, sigs.get(user.id, []), grand.get(user.id, []),
                      public_owners=public_owners)
        for inst_id, kind in sorted(st['pending'].items()):
            rows.append((user.id, inst_id, kind))
    return rows


def request_signature(user, admin, now=None):
    """Ask ``user`` to sign and log the request.

    Grandfathered rights keep working for ``INVITE_WINDOW_DAYS`` more (a window
    with ``keeps_rights``). Needs whose window had expired get a fresh one:
    pressing the button is the admin's conscious decision to ask again. Returns
    ``(institution ids to sign, earliest deadline)``. Caller commits and mails.
    """
    from .models import AgreementDeadline, AgreementInvite
    now = now or _utcnow()
    invite_until = now + timedelta(days=_window_days('AGREEMENTS_INVITE_WINDOW_DAYS',
                                                     INVITE_WINDOW_DAYS))
    AgreementDeadline.query.filter(AgreementDeadline.user_id == user.id,
                                   AgreementDeadline.expired_at.isnot(None)) \
        .delete(synchronize_session=False)
    forget(user)
    db.session.flush()
    st = state(user)
    for inst_id in st['grandfathered']:
        row = AgreementDeadline.query.get((user.id, inst_id))
        if row is None:
            db.session.add(AgreementDeadline(user_id=user.id, institution_id=inst_id,
                                             kind=st['needs'][inst_id], opened_at=now,
                                             deadline=invite_until, keeps_rights=True))
    db.session.flush()
    sync_windows([user], now=now)
    forget(user)
    st = state(user)
    to_sign = sorted(st['to_sign'])
    db.session.add(AgreementInvite(user_id=user.id,
                                   invited_by_id=getattr(admin, 'id', None),
                                   institution_ids=to_sign))
    deadline = min(st['deadlines'].values()) if st['deadlines'] else None
    return to_sign, deadline


# ── Signing windows ──────────────────────────────────────────────────────────

def _clear_flags(user, inst_id):
    """Withdraw every right ``user`` holds in ``inst_id``. True if one was set."""
    cleared = False
    for link in getattr(user, 'institution_links', None) or []:
        if link.institution_id == inst_id and link_has_rights(link):
            for col in ('can_view_ct', 'can_view_pam', 'can_export_ct', 'can_export_pam',
                        'can_manage_ct', 'can_manage_pam'):
                setattr(link, col, False)
            cleared = True
    return cleared


def sync_windows(users, now=None, public_owners=None):
    """Open, close and tidy the signing windows of ``users``. Caller commits.

    * A pending need without a window gets one of ``GRANT_WINDOW_DAYS``.
    * A window past its deadline and still unsigned closes: grandfathered
      coverage of that institution is deleted and its flags are cleared. If the
      need remains (it comes from a verifier role, not from a flag) the row is
      kept as expired: still withheld, no longer asked.
    * Windows of needs that are signed or gone are deleted.

    Returns ``[(user_id, inst_id)]`` whose rights were withdrawn (for the log).
    """
    from .models import AgreementDeadline, AgreementGrandfathered
    users = [u for u in users if u is not None and getattr(u, 'id', None) and not is_admin(u)]
    if not enforced() or not users:
        return []
    now = now or _utcnow()
    grant_until = now + timedelta(days=_window_days('AGREEMENTS_GRANT_WINDOW_DAYS',
                                                    GRANT_WINDOW_DAYS))
    owners = public_owners if public_owners is not None else \
        {m: public_owner_ids(m) for m in MODULES}
    available = available_kinds()
    withdrawn = []
    for user in users:
        sigs, grand = coverage_rows([user.id])
        rows = deadline_rows([user.id]).get(user.id, [])
        st = evaluate(user, sigs.get(user.id, []), grand.get(user.id, []),
                      public_owners=owners, available=available, deadlines=rows)
        # 1. Close windows past their deadline.
        changed = False
        for row in rows:
            if row.expired_at is not None or row.deadline > now:
                continue
            inst_id = row.institution_id
            unsigned = inst_id in st['pending'] or inst_id in st['grandfathered']
            if not unsigned:
                db.session.delete(row)
                continue
            AgreementGrandfathered.query.filter_by(
                user_id=user.id, institution_id=inst_id).delete(synchronize_session=False)
            if _clear_flags(user, inst_id):
                withdrawn.append((user.id, inst_id))
            if inst_id in needs(user, public_owners=owners):
                row.expired_at = now
            else:
                db.session.delete(row)
            changed = True
        if changed:
            db.session.flush()
            forget(user)
            sigs, grand = coverage_rows([user.id])
            rows = deadline_rows([user.id]).get(user.id, [])
            st = evaluate(user, sigs.get(user.id, []), grand.get(user.id, []),
                          public_owners=owners, available=available, deadlines=rows)
        # 2. Tidy windows of needs that are signed or gone; 3. open new ones.
        by_inst = {r.institution_id: r for r in rows}
        for inst_id, row in by_inst.items():
            still = inst_id in st['pending'] or (row.keeps_rights
                                                 and inst_id in st['grandfathered'])
            if not still:
                db.session.delete(row)
        for inst_id, kind in st['pending'].items():
            if inst_id not in by_inst:
                db.session.add(AgreementDeadline(user_id=user.id, institution_id=inst_id,
                                                 kind=kind, opened_at=now,
                                                 deadline=grant_until))
        forget(user)
    db.session.flush()
    return withdrawn
