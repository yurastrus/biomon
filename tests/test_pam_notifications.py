# SPDX-License-Identifier: AGPL-3.0-only
"""Weekly PAM reminder (app/pam/notifications.py).

The counting SQL runs on a throwaway PostgreSQL (optional dev package
``pgserver``, as in test_pam_consensus_trigger.py); those tests are skipped
without it. The rest (recipients, threshold, opt-out, letter) needs no pam_db.
"""
import shutil
import tempfile
from unittest.mock import patch

import pytest
from flask_login import AnonymousUserMixin

from app.pam import notifications as pn

SCHEMA = """
CREATE TABLE species (species_id INTEGER PRIMARY KEY, required_role TEXT);
CREATE TABLE locations (location_id INTEGER PRIMARY KEY, visibility_level INTEGER);
CREATE TABLE location_institutions (location_id INTEGER, institution_id INTEGER);
CREATE TABLE recordings (recording_id INTEGER PRIMARY KEY, location_id INTEGER);
CREATE TABLE segments (id SERIAL PRIMARY KEY, species_id INTEGER, recording_id INTEGER,
                       status VARCHAR DEFAULT 'pending');
CREATE TABLE segment_verifications (segment_id INTEGER, user_id INTEGER,
                                    verification_result INTEGER);
"""


@pytest.fixture(scope='module')
def pg():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine
    root = tempfile.mkdtemp(prefix='pamrem_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    eng = create_engine(srv.get_uri())
    with eng.begin() as c:
        c.exec_driver_sql(SCHEMA)
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def world(pg, app, db_session, make_user):
    """Own institutions A, B; foreign C; one public location.

    A: 3 segments, B: 1, a location shared by A and B: 1, public: 2,
    C private: 4 (invisible), A: 1 already voted on by the user, A: 1 closed,
    A: 2 of a bat species (required_role = 'admin'), 1 segment with no recording.
    """
    from sqlalchemy import text
    from app.models import Institution, UserInstitution

    inst = {}
    for code, name in (('A', 'Заповідник А'), ('B', 'Парк Б'), ('C', 'Чужа')):
        inst[code] = Institution(name_uk=name, code=f'PR-{code}')
        db_session.add(inst[code])
    db_session.flush()

    user = make_user(username='pamver', roles=('pam_verifier',))
    user.email = 'pamver@example.org'
    for code in ('A', 'B'):
        user.institution_links.append(UserInstitution(
            institution_id=inst[code].id, can_view_pam=True))
    db_session.commit()

    with pg.begin() as c:
        c.execute(text('TRUNCATE species, locations, location_institutions, recordings, '
                       'segments, segment_verifications RESTART IDENTITY'))
        c.execute(text("INSERT INTO species VALUES (1, NULL), (2, 'admin')"))
        rec_id = [0]

        def loc(lid, codes, public=False):
            c.execute(text('INSERT INTO locations VALUES (:l, :v)'),
                      {'l': lid, 'v': 0 if public else 1})
            for code in codes:
                c.execute(text('INSERT INTO location_institutions VALUES (:l, :i)'),
                          {'l': lid, 'i': inst[code].id})
            rec_id[0] += 1
            c.execute(text('INSERT INTO recordings VALUES (:r, :l)'),
                      {'r': rec_id[0], 'l': lid})
            return rec_id[0]

        def seg(rec, n=1, status='pending', species=1):
            ids = []
            for _ in range(n):
                ids.append(c.execute(text(
                    'INSERT INTO segments (species_id, recording_id, status) '
                    'VALUES (:s, :r, :st) RETURNING id'),
                    {'s': species, 'r': rec, 'st': status}).scalar())
            return ids

        ra, rb, rab = loc(1, 'A'), loc(2, 'B'), loc(3, 'AB')
        rpub, rc = loc(4, '', public=True), loc(5, 'C')
        seg(ra, 3)
        seg(rb, 1)
        seg(rab, 1)
        seg(rpub, 2)
        seg(rc, 4)
        voted = seg(ra, 1)[0]
        c.execute(text('INSERT INTO segment_verifications VALUES (:s, :u, 1)'),
                  {'s': voted, 'u': user.id})
        seg(ra, 1, status='verified')
        seg(ra, 2, species=2)
        seg(None, 1)
    return {'user': user, 'inst': inst, 'pg': pg}


def _breakdown(world, user=None):
    with world['pg'].connect() as conn:
        return pn.pending_breakdown(conn, user or world['user'])


def test_breakdown_counts_what_the_verifier_may_open(world):
    b = _breakdown(world)
    # 3 A + 1 B + 1 shared + 2 public; not C, not voted, not closed, not bats,
    # not the segment without a recording.
    assert b['total'] == 7
    assert dict(b['institutions']) == {'Заповідник А': 4, 'Парк Б': 2}
    assert b['other'] == 2
    assert b['is_admin'] is False


def test_breakdown_admin_sees_everything(world, make_user):
    admin = make_user(username='pamadmin', roles=('admin',))
    b = _breakdown(world, admin)
    # every pending segment: 3+1+1+2+4+1 voted-by-other +2 bats +1 no recording
    assert b['total'] == 15
    assert dict(b['institutions']) == {'Заповідник А': 7, 'Парк Б': 2, 'Чужа': 4}
    assert b['other'] == 3  # public location + segment without a recording


def test_breakdown_without_institutions_is_public_pool(world, make_user):
    vol = make_user(username='pamvol', roles=('pam_verifier',))
    b = _breakdown(world, vol)
    assert b['total'] == 2
    assert b['institutions'] == []
    assert b['other'] == 2


def test_access_sql_matches_request_wrapper(app, make_user):
    """The route wrapper must stay the same rule as the user-explicit function."""
    from app.pam import routes
    user = make_user(username='pamwrap', roles=('pam_verifier',))
    with app.test_request_context():
        with patch.object(routes, 'current_user', user):
            assert routes._segment_access_sql('seg') == routes.segment_access_sql_for(user, 'seg')
        with patch.object(routes, 'current_user', AnonymousUserMixin()):
            sql, params = routes._segment_access_sql('x')
    assert 'visibility_level = 0' in sql and params == {}


def test_send_respects_threshold_and_opt_out(app, db_session, make_user):
    many = make_user(username='many', roles=('pam_verifier',))
    few = make_user(username='few', roles=('pam_verifier',))
    off = make_user(username='off', roles=('pam_verifier',))
    noaddr = make_user(username='noaddr', roles=('pam_verifier',))
    many.email, few.email, off.email = 'm@example.org', 'f@example.org', 'o@example.org'
    off.notify_pam_pending = False
    db_session.commit()

    counts = {'many': 12, 'few': 3, 'off': 500, 'noaddr': 99}

    def fake(conn, user):
        # Users other tests leave behind count 0, so only ours can get a letter.
        return {'total': counts.get(user.username, 0), 'institutions': [],
                'other': 0, 'is_admin': False}

    with patch.object(pn, '_engine') as eng, \
            patch.object(pn, 'pending_breakdown', side_effect=fake), \
            patch.object(pn, '_send_reminder_email') as send:
        names = {u.username for u in pn.reminder_recipients()}
        assert {'many', 'few'} <= names and not names & {'off', 'noaddr'}

        sent, _ = pn.send_pam_verification_reminders()
        assert sent == 1
        assert [c.args[0].username for c in send.call_args_list] == ['many']

        send.reset_mock()
        sent, _ = pn.send_pam_verification_reminders(dry_run=True)
        assert sent == 1 and not send.called

        # --only: role and threshold ignored, opt-out kept.
        sent, _ = pn.send_pam_verification_reminders(only=['few', 'off', 'ghost'])
        assert sent == 1
        assert [c.args[0].username for c in send.call_args_list] == ['few']
    assert eng.called


def test_no_role_returns_zero(app, db_session):
    from app.models import Role
    with app.app_context(), patch.object(Role, 'query') as q:
        q.filter_by.return_value.first.return_value = None
        assert pn.send_pam_verification_reminders() == (0, 0)


def test_one_failure_does_not_stop_the_rest(app, db_session, make_user):
    users = []
    for name in ('a1', 'a2'):
        u = make_user(username=name, roles=('pam_verifier',))
        u.email = f'{name}@example.org'
        users.append(u)
    db_session.commit()
    breakdown = {'total': 20, 'institutions': [], 'other': 20, 'is_admin': False}
    with patch.object(pn, '_engine'), \
            patch.object(pn, 'reminder_recipients', return_value=users), \
            patch.object(pn, 'pending_breakdown', return_value=breakdown), \
            patch.object(pn, '_send_reminder_email',
                         side_effect=[RuntimeError('smtp'), None]) as send:
        sent, skipped = pn.send_pam_verification_reminders()
    assert send.call_count == 2 and sent == 1


def test_letter_text(app, make_user):
    user = make_user(username='letter', roles=('pam_verifier',))
    user.email = 'letter@example.org'
    breakdown = {'total': 22, 'institutions': [('Заповідник А', 20), ('Парк Б', 3)],
                 'other': 1, 'is_admin': False}
    with app.app_context(), patch.object(pn.mail, 'send') as send:
        pn._send_reminder_email(user, 22, breakdown)
    msg = send.call_args.args[0]
    assert _subj(msg.subject).startswith('У вас 22 сегменти')
    assert msg.recipients == ['letter@example.org']
    assert '/uk/pam/verification/verify' in msg.body
    assert 'Заповідник А: 20' in msg.body and 'Публічні локації: 1' in msg.body
    assert 'кільком установам' in msg.body  # 20 + 3 + 1 > 22
    assert 'PAM' in msg.body and '/uk/profile' in msg.body


@pytest.mark.parametrize('n,word', [(1, 'сегмент'), (3, 'сегменти'), (5, 'сегментів'),
                                    (11, 'сегментів'), (21, 'сегмент'), (104, 'сегменти')])
def test_pluralize(n, word):
    assert pn._pluralize_uk(n, 'сегмент', 'сегменти', 'сегментів') == word


def test_pam_pref_registered():
    from app.utils.notification_prefs import NOTIFICATION_PREFS
    assert 'pam_pending' in {p.key for p in NOTIFICATION_PREFS}


def _subj(raw):
    """Decode the RFC 2047 subject the reminder now builds itself."""
    from email.header import decode_header, make_header
    return str(make_header(decode_header(raw)))
