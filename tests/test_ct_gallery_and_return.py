"""Gallery of all closed series and returning a series for identification.

Gallery SQL runs on a throwaway PostgreSQL (pgserver): the access filter uses
ANY(array). The return mechanism runs on the usual SQLite fixtures.
"""
import shutil
import tempfile
from datetime import datetime
from unittest.mock import patch

import pytest
from flask import g

from app.camera_traps.consensus import voters_to_outvote
from app.camera_traps.models import Identification
from app.camera_traps.utils import (check_consensus_for_observation, closing_decision,
                                    migrate_pending_observations_to_single_identification,
                                    return_for_identification)

FOX, BADGER, EMPTY, HUMAN = 1, 2, -1, -5


# ── returning a series ───────────────────────────────────────────────────────

@pytest.mark.parametrize('per_species,voters,expected', [
    ({FOX: (1, 1)}, 1, 3),                      # one person: two new ones outvote
    ({FOX: (2, 1)}, 2, 5),
    ({FOX: (2, 1), BADGER: (1, 1)}, 3, 6),
    ({}, 0, 1),
])
def test_voters_to_outvote(per_species, voters, expected):
    assert voters_to_outvote(per_species, voters) == expected


@pytest.fixture
def majority(app, monkeypatch):
    monkeypatch.setitem(app.config, 'CAMERA_TRAP_CONFIG',
                        {'MIN_IDENTIFICATIONS': 2, 'CONSENSUS_MODE': 'majority'})
    with app.app_context():
        yield


@pytest.fixture
def series(ct_session, make_ct_observation, make_ct_photo, make_ct_location):
    """vote(user, species) on a two-photo series; .obs is the series."""
    obs = make_ct_observation(location=make_ct_location(visibility_level=0), status='pending')
    photos = [make_ct_photo(observation=obs, status='pending') for _ in range(2)]

    def vote(user, species):
        for p in photos:
            ct_session.add(Identification(photo_id=p.id, user_id=user, species_id=species,
                                          quantity=1))
        ct_session.commit()
        check_consensus_for_observation(obs.id, db_session=ct_session)
        ct_session.commit()
        return obs.status
    vote.obs, vote.photos = obs, photos
    return vote


def test_returned_series_closes_only_when_newcomers_could_outvote(majority, ct_session, series):
    series(1, FOX)
    assert series(2, FOX) == 'completed'
    series.obs.flagged, series.obs.flag_note = True, 'це борсук'
    assert return_for_identification(series.obs, ct_session) == 5
    ct_session.commit()
    assert series.obs.status == 'pending' and series.obs.flagged is False
    assert series.obs.flag_note is None
    assert {p.status for p in series.photos} == {'pending'}
    # 2:1 and 2:2 would have been fox or a tie; the third new vote decides
    assert series(3, BADGER) == 'pending'
    assert series(4, BADGER) == 'pending'
    assert series(5, BADGER) == 'completed'
    assert ct_session.query(Identification).count() == 10   # nobody's vote was lost


def test_returned_series_may_confirm_the_old_answer(majority, ct_session, series):
    series(1, FOX), series(2, FOX)
    return_for_identification(series.obs, ct_session)
    assert [series(u, FOX) for u in (3, 4, 5)] == ['pending', 'pending', 'completed']


def test_weighted_rule_and_recount_respect_the_floor(app, ct_session, series):
    votes = [(1, FOX, 1), (2, FOX, 1)]
    config = {'MIN_IDENTIFICATIONS': 1, 'CONSENSUS_MODE': 'weighted'}
    weights = {(1, FOX): 0.9, (2, FOX): 0.9}
    with app.app_context():
        assert closing_decision(1, votes, ct_session, config, weights=weights, ai=None)[0] == FOX
        assert closing_decision(1, votes, ct_session, config, weights=weights, ai=None,
                                min_voters=5) is None


@pytest.mark.parametrize('mode', ['majority', 'weighted'])
def test_admin_recount_leaves_a_returned_series_open(app, monkeypatch, ct_session, series, mode):
    monkeypatch.setitem(app.config, 'CAMERA_TRAP_CONFIG',
                        {'MIN_IDENTIFICATIONS': 2, 'CONSENSUS_MODE': mode})
    with app.app_context(), \
         patch('app.camera_traps.utils.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.utils.close_ct_session'), \
         patch('app.camera_traps.verifier_weights.weights_available', return_value=True), \
         patch('app.camera_traps.verifier_weights.load_weights',
               return_value={(1, FOX): 0.9, (2, FOX): 0.9}), \
         patch('app.camera_traps.verifier_weights.series_ai_answers', return_value={}):
        series(1, FOX), series(2, FOX)
        assert series.obs.status == 'completed'
        return_for_identification(series.obs, ct_session)
        ct_session.commit()
        assert migrate_pending_observations_to_single_identification() == 0
        assert series.obs.status == 'pending'
        series.obs.min_voters = 2
        ct_session.commit()
        assert migrate_pending_observations_to_single_identification() == 1


def test_archived_series_cannot_be_returned(majority, ct_session, series):
    series.obs.status = 'archived'
    assert return_for_identification(series.obs, ct_session) is None
    assert series.obs.status == 'archived' and series.obs.min_voters is None


def test_return_route_is_admin_only(app, auth_client, ct_session, series, make_ct_species):
    make_ct_species(id=FOX)
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'):
        for u in (1, 2):
            ct_session.add(Identification(photo_id=series.photos[0].id, user_id=u,
                                          species_id=FOX, quantity=1))
        series.obs.status, series.obs.flagged = 'completed', True
        ct_session.commit()
        url = f'/uk/camera-traps/observation/{series.obs.id}/return'
        auth_client(role='manager').post(url)
        assert series.obs.status == 'completed'
        g.pop('_login_user', None)
        admin = auth_client(role='admin')
        html = admin.get('/uk/camera-traps/admin/flagged').get_data(as_text=True)
        assert url in html and '<strong>Лисиця</strong> (2)' in html
        assert admin.post(url).status_code == 302
        ct_session.refresh(series.obs)
        assert (series.obs.status, series.obs.min_voters, series.obs.flagged) == ('pending', 5, False)


def test_return_selected_flagged(app, auth_client, ct_session, make_ct_observation, make_ct_photo,
                            make_ct_location, make_ct_species):
    make_ct_species(id=FOX)
    loc = make_ct_location(visibility_level=0)

    def flagged(status, people, flag=True):
        obs = make_ct_observation(location=loc, status=status)
        photo = make_ct_photo(observation=obs, status='completed')
        for u in range(1, people + 1):
            ct_session.add(Identification(photo_id=photo.id, user_id=u, species_id=FOX, quantity=1))
        obs.flagged = flag
        return obs
    two, one, archived = flagged('completed', 2), flagged('completed', 1), flagged('archived', 2)
    plain, left = flagged('completed', 2, flag=False), flagged('completed', 2)
    ct_session.commit()
    url = '/uk/camera-traps/admin/flagged/return-selected'
    # `left` is not ticked: it stays in the list with its flag.
    data = {'obs_ids': [str(o.id) for o in (two, one, archived, plain)] + ['x', '']}
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'):
        auth_client(role='manager').post(url, data=data)
        assert two.status == 'completed'
        g.pop('_login_user', None)
        admin = auth_client(role='admin')
        html = admin.get('/uk/camera-traps/admin/flagged').get_data(as_text=True)
        boxes = {int(part.split('"')[0]) for part in html.split('name="obs_ids" value="')[1:]}
        assert boxes == {two.id, one.id, left.id}      # nothing to tick on an archived one
        assert 'id="flagged-search"' in html
        assert admin.post(url, data=data).status_code == 302
        assert admin.post(url).status_code == 302          # nothing sent: nothing done
        ct_session.expire_all()
        state = [(o.status, o.min_voters, o.flagged) for o in (two, one, archived, plain, left)]
        assert state == [('pending', 5, False), ('pending', 3, False), ('archived', None, True),
                         ('completed', None, False), ('completed', None, True)]


# ── gallery ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope='module')
def pg():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine
    from app.camera_traps import models  # noqa: F401
    from app.camera_traps.database import CTBase
    root = tempfile.mkdtemp(prefix='ctgallery_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    eng = create_engine(srv.get_uri())
    CTBase.metadata.create_all(eng)
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def gallery(pg, app, db_session):
    """Series on a public location (institution 1) and a closed one (2)."""
    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker
    from app.models import Institution
    from app.camera_traps import models as m
    insts = [Institution(name_uk='Перша', code='G1', ecoregion_uk='Розточчя'),
             Institution(name_uk='Друга', code='G2', ecoregion_uk='Карпати')]
    db_session.add_all(insts)
    db_session.commit()
    s = sessionmaker(bind=pg)()
    s.execute(text('TRUNCATE species, locations, observations, photos, identifications, '
                   'location_institutions RESTART IDENTITY CASCADE'))
    s.add_all([m.Species(id=i, scientific_name=n, category='x', common_name_ua=u) for i, n, u in [
        (FOX, 'Vulpes vulpes', 'Лисиця'), (BADGER, 'Meles meles', 'Борсук'),
        (EMPTY, 'empty', 'Пусто'), (HUMAN, 'Homo sapiens', 'Людина')]])
    for i, level in ((1, 0), (2, 1)):
        s.add(m.Location(id=i, name=f'L{i}', latitude=49.5 + i, longitude=24.5, visibility_level=level))
    s.flush()
    for i in (1, 2):
        s.execute(m.location_institutions.insert().values(location_id=i, institution_id=insts[i - 1].id))

    def add(obs_id, loc, day, votes, status='completed', favorite=False, photo_status=None):
        when = datetime(2026, 5, day, 23, 30)
        s.add(m.Observation(id=obs_id, location_id=loc, series_start_time=when,
                            series_end_time=when, status=status, uploaded_by_id=1))
        s.flush()
        for k in range(2):
            p = m.Photo(id=obs_id * 10 + k, observation_id=obs_id, original_filename=f'{k}.jpg',
                        system_filename=f'{obs_id}_{k}.jpg', captured_at=when,
                        status=('completed' if favorite and k == 0 else None) or photo_status or status,
                        is_favorite=favorite and k == 0)
            s.add(p)
            s.flush()
            for user, species in votes:
                s.add(Identification(photo_id=p.id, user_id=user, species_id=species, quantity=1))
        s.commit()
    add(1, 1, 1, [(1, FOX), (2, FOX)])
    add(2, 1, 2, [(1, BADGER), (2, BADGER), (1, FOX), (2, FOX)], favorite=True)
    add(3, 1, 3, [(1, EMPTY), (2, EMPTY)])
    add(4, 1, 4, [(1, FOX), (2, FOX), (1, HUMAN), (2, HUMAN)])
    add(5, 2, 5, [(1, FOX), (2, FOX)])
    add(6, 1, 6, [(1, FOX)], status='pending')
    add(7, 1, 7, [(1, FOX), (2, FOX)], status='archived')
    add(8, 1, 8, [(1, FOX), (2, FOX)], status='archived', favorite=True)
    with patch('app.camera_traps.routes.get_ct_session', return_value=s), \
         patch('app.camera_traps.routes.close_ct_session', side_effect=s.rollback):
        yield insts
    s.close()


def _ids(client, **params):
    g.pop('_login_user', None)
    params = {'species_id': 0, 'mode': 'all', **params}
    r = client.get('/uk/camera-traps/api/gallery/photos', query_string=params)
    return [x['observation_id'] for x in r.get_json().get('series', [])]


def test_all_mode_shows_series_whose_photos_are_on_disk(gallery, auth_client):
    # not 6 (pending) and not 7 (photos deleted); 8 keeps its favourite photo
    admin = auth_client(role='admin')
    assert _ids(admin) == [8, 5, 4, 3, 2, 1]
    r = admin.get('/uk/camera-traps/api/gallery/photos?species_id=0&mode=all').get_json()
    assert r['total_series'] == 6
    assert [len(x['photos']) for x in r['series']] == [1, 2, 2, 2, 2, 2]
    assert {'Лисиця', 'Борсук'} == set(r['series'][4]['species_name'].split(', '))
    assert _ids(admin, limit=2, offset=2) == [4, 3]


def test_anonymous_sees_public_animals_without_people(gallery, app):
    anonymous = app.test_client()
    # not 5 (closed location), not 3 (empty), not 4 (a person next to the fox)
    assert _ids(anonymous) == [8, 2, 1]
    assert _ids(anonymous, species_id=HUMAN) == [] and _ids(anonymous, species_id=EMPTY) == []
    item = anonymous.get('/uk/camera-traps/api/gallery/photos?species_id=0&mode=all').get_json()['series'][0]
    assert 'flagged' not in item and 'added_by' not in item


def test_favorites_stay_the_default_mode(gallery, app):
    r = app.test_client().get('/uk/camera-traps/api/gallery/photos?species_id=0').get_json()
    assert [x['observation_id'] for x in r['series']] == [8, 2]
    assert all(p['is_favorite'] for x in r['series'] for p in x['photos'])


def test_scope_dates_and_species_filters(gallery, auth_client):
    admin = auth_client(role='admin')
    first, second = gallery
    assert _ids(admin, scope=f'institution:{second.id}') == [5]
    assert _ids(admin, scope='ecoregion:Карпати') == [5]
    assert _ids(admin, date_from='2026-05-02', date_to='2026-05-03') == [3, 2]
    assert _ids(admin, species_id=BADGER) == [2]
    assert _ids(admin, date_from='nonsense') == [8, 5, 4, 3, 2, 1]
    r = admin.get('/uk/camera-traps/api/gallery/species',
                  query_string={'mode': 'all', 'scope': f'institution:{second.id}'}).get_json()
    assert [x['id'] for x in r['species']] == [0, FOX]


def test_member_sees_their_closed_location_and_scope_adds_no_rights(gallery, app, db_session, make_user):
    from app.models import UserInstitution
    u = make_user(username='member', roles=('ct_verifier',))
    u.institution_links.append(UserInstitution(institution_id=gallery[1].id, can_view_ct=True))
    v = make_user(username='outsider', roles=('ct_verifier',))
    db_session.commit()

    def client(user):
        cl = app.test_client()
        with cl.session_transaction() as sess:
            sess['_user_id'], sess['_fresh'] = str(user.id), True
        return cl
    assert _ids(client(u)) == [8, 5, 2, 1]
    assert _ids(client(v)) == [8, 2, 1]
    assert _ids(client(v), scope=f'institution:{gallery[1].id}') == []


def test_page_offers_mode_filters_and_flag(gallery, auth_client, app):
    html = auth_client(role='admin').get('/uk/camera-traps/gallery?mode=all').get_data(as_text=True)
    assert 'value="all" checked' in html and 'id="scope-select"' in html and 'Карпати' in html
    assert '<button type="button" id="gallery-flag-btn"' in html
    g.pop('_login_user', None)
    html = app.test_client().get('/uk/camera-traps/gallery').get_data(as_text=True)
    assert 'value="favorites" checked' in html and '<select id="scope-select"' not in html
    assert '<button type="button" id="gallery-flag-btn"' not in html
