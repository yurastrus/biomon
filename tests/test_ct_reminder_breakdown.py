"""Weekly CT reminder: pending series split by institution and public locations."""
from unittest.mock import patch

import pytest

from app.camera_traps.notifications import (
    _pending_breakdown, _breakdown_lines, _send_reminder_email,
)


@pytest.fixture
def world(app, db_session, ct_session, make_user, make_ct_location,
          make_ct_observation, make_ct_photo):
    """Two own institutions (A, B), one foreign (C), one public location.

    A: 3 series, B: 1 series, a location shared by A and B: 1 series,
    public (no own institution): 2 series, C private: 4 series (invisible),
    A: 1 series the user already voted on, A: 1 closed series.
    """
    from app.models import Institution, UserInstitution
    from app.camera_traps.models import Identification, location_institutions

    inst = {}
    for code, name in (('A', 'Заповідник А'), ('B', 'Парк Б'), ('C', 'Чужа')):
        inst[code] = Institution(name_uk=name, code=f'RB-{code}')
        db_session.add(inst[code])
    db_session.flush()

    user = make_user(username='verif', roles=('ct_verifier',))
    user.email = 'verif@example.org'
    for code in ('A', 'B'):
        user.institution_links.append(UserInstitution(
            institution_id=inst[code].id, can_view_ct=True))
    db_session.commit()

    def loc(name, codes, public=False):
        l = make_ct_location(name=name, visibility_level=0 if public else 1)
        for c in codes:
            ct_session.execute(location_institutions.insert().values(
                location_id=l.id, institution_id=inst[c].id))
        ct_session.commit()
        return l

    def series(location, n, **kw):
        for _ in range(n):
            make_ct_photo(observation=make_ct_observation(
                location=location, status=kw.get('status', 'pending')))

    a, b = loc('A1', ['A']), loc('B1', ['B'])
    ab = loc('AB', ['A', 'B'])
    pub = loc('PUB', [], public=True)
    c = loc('C1', ['C'])
    series(a, 3)
    series(b, 1)
    series(ab, 1)
    series(pub, 2)
    series(c, 4)
    series(a, 1, status='completed')
    voted = make_ct_observation(location=a, status='pending')
    photo = make_ct_photo(observation=voted)
    ct_session.add(Identification(photo_id=photo.id, user_id=user.id))
    ct_session.commit()
    return user


def test_breakdown_splits_own_institutions_and_public(app, ct_session, world):
    with app.app_context():
        bd = _pending_breakdown(ct_session, world)

    assert bd['total'] == 7                        # 3 + 1 + 1 + 2, C hidden
    assert bd['institutions'] == [('Заповідник А', 4), ('Парк Б', 2)]
    assert bd['other'] == 2                        # public only
    assert not bd['is_admin']


def test_breakdown_lines_show_rows_total_and_shared_note(app, ct_session, world):
    with app.app_context():
        lines = _breakdown_lines(_pending_breakdown(ct_session, world))

    assert lines[:4] == ['  Заповідник А: 4', '  Парк Б: 2',
                         '  Публічні локації: 2', '  Всього: 7']
    assert 'кільком установам' in lines[4]


def test_user_without_institutions_sees_public_only(app, db_session, ct_session,
                                                    make_user, make_ct_location,
                                                    make_ct_observation, make_ct_photo):
    u = make_user(username='lonely', roles=('ct_verifier',))
    pub = make_ct_location(name='P', visibility_level=0)
    hidden = make_ct_location(name='H', visibility_level=1)
    for loc in (pub, pub, hidden):
        make_ct_photo(observation=make_ct_observation(location=loc, status='pending'))

    with app.app_context():
        bd = _pending_breakdown(ct_session, u)
        lines = _breakdown_lines(bd)

    assert (bd['total'], bd['institutions'], bd['other']) == (2, [], 2)
    assert lines == ['  Публічні локації: 2', '  Всього: 2']


def test_email_body_contains_breakdown(app, ct_session, world):
    with app.app_context():
        bd = _pending_breakdown(ct_session, world)
        with patch('app.camera_traps.notifications.mail') as mail:
            _send_reminder_email(world, bd['total'], bd)

    msg = mail.send.call_args.args[0]
    assert _subj(msg.subject).startswith('У вас 7 серій')
    assert 'Заповідник А: 4' in msg.body
    assert 'Публічні локації: 2' in msg.body
    assert 'Всього: 7' in msg.body


def test_admin_rows_cover_every_institution(app, db_session, ct_session, world,
                                            make_user):
    admin = make_user(username='boss', roles=('admin', 'ct_verifier'))
    with app.app_context():
        bd = _pending_breakdown(ct_session, admin)
        lines = _breakdown_lines(bd)

    # Admin sees C too and has voted on nothing: 3+1+1+2+4 + the voted one in A.
    assert bd['total'] == 12
    assert bd['institutions'] == [('Заповідник А', 5), ('Чужа', 4), ('Парк Б', 2)]
    assert bd['other'] == 2
    assert '  Локації без установи: 2' in lines


def test_subject_says_photo(app, make_user):
    """The subject must say these are photo series (PAM sends a similar letter)."""
    from app.camera_traps import notifications
    user = make_user(username='subj', roles=('ct_verifier',))
    user.email = 'subj@example.org'
    with app.app_context(), patch.object(notifications.mail, 'send') as send:
        _send_reminder_email(user, 29195)
    assert _subj(send.call_args.args[0].subject) == 'У вас 29195 серій фото для ідентифікації, biomon'


def _subj(raw):
    """Decode the RFC 2047 subject the reminder now builds itself."""
    from email.header import decode_header, make_header
    return str(make_header(decode_header(raw)))
