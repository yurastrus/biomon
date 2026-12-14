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

Nothing is withheld for admins, nor when ``AGREEMENTS_ENFORCED`` is false (the
test configuration), nor for a kind whose text is not on the site yet: a right
that nobody could ever sign for would simply be lost (see :func:`available_kinds`).
"""
import time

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
             available=None):
    """Full state of one person. Pure: everything comes in as arguments.

    ``available`` is the set of kinds whose text exists (None = all). A need of
    an unavailable kind is never pending.

    Returns a dict with ``needs``, ``pending`` ({inst: kind} not covered),
    ``grandfathered`` (inst ids covered only by a grandfathered row) and
    ``withheld_modules`` (modules whose verifier role is withheld).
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
    return {'needs': need, 'pending': pending, 'grandfathered': grand_only,
            'withheld_modules': withheld_modules}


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
        return {'needs': {}, 'pending': {}, 'grandfathered': set(), 'withheld_modules': set()}
    cached = _cached(user, _CACHE_ATTR)
    if cached is not None:
        return cached
    if not enforced() or is_admin(user):
        result = {'needs': {}, 'pending': {}, 'grandfathered': set(),
                  'withheld_modules': set()}
    else:
        roles = raw_roles(user)
        has_links = any(link_has_rights(l) for l in (user.institution_links or []))
        if not has_links and not (roles & set(VERIFIER_ROLE.values())):
            result = {'needs': {}, 'pending': {}, 'grandfathered': set(),
                      'withheld_modules': set()}
        else:
            sigs, grand = coverage_rows([user.id])
            result = evaluate(user, sigs.get(user.id, []), grand.get(user.id, []),
                              roles=roles, available=available_kinds())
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
    'last_invite': datetime|None}}``. Empty dict when enforcement is off.
    """
    from .models import AgreementInvite
    users = list(users)
    if not enforced() or not users:
        return {}
    owners = {m: public_owner_ids(m) for m in MODULES}
    available = available_kinds()
    sigs, grand = coverage_rows([u.id for u in users])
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
                      public_owners=owners, available=available)
        if not st['needs']:
            continue
        out[user.id] = {
            'pending': sorted(st['pending']),
            'grandfathered': sorted(st['grandfathered']),
            'signed': sorted(set(st['needs']) - set(st['pending']) - st['grandfathered']),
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


def request_signature(user, admin):
    """Withdraw grandfathered coverage of ``user`` and log the request.

    Returns the institution ids the person now has to sign for (pending after
    the change). Caller commits and sends the email.
    """
    from .models import AgreementGrandfathered, AgreementInvite
    AgreementGrandfathered.query.filter_by(user_id=user.id).delete(synchronize_session=False)
    forget(user)
    db.session.flush()
    pending = sorted(state(user)['pending'])
    db.session.add(AgreementInvite(user_id=user.id,
                                   invited_by_id=getattr(admin, 'id', None),
                                   institution_ids=pending))
    return pending
