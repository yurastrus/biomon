"""Species proposed from /identify (2026-12).

A verifier names a species missing from the list. The vote is stored as
"Other species" (-2) with proposal_id, so the series waits in the queue; an
admin approves (new species), merges (existing species) or rejects. Approve
and merge rewrite the votes and recount pending series. Consensus runs for
real against the in-memory SQLite session, as in test_ct_identify_multi_species.
"""
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
import requests

from app.camera_traps import species_proposals as sp

SUBMIT_URL = '/uk/camera-traps/api/submit-identification'
PROPOSE_URL = '/uk/camera-traps/api/species-proposals'
IDENTIFY_URL = '/uk/camera-traps/identify'
ADMIN_LIST_URL = '/uk/camera-traps/admin/species'


@pytest.fixture(autouse=True)
def two_verifiers_close_a_series(app, monkeypatch):
    monkeypatch.setitem(app.config, 'CAMERA_TRAP_CONFIG',
                        dict(app.config.get('CAMERA_TRAP_CONFIG') or {}, MIN_IDENTIFICATIONS=2))


@pytest.fixture
def ct(ct_session):
    from app.camera_traps import models as m
    m.identification_behaviors.create(bind=ct_session.get_bind(), checkfirst=True)
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'), \
         patch('app.camera_traps.routes.get_species_ranking', return_value={}), \
         patch('app.camera_traps.routes.get_behavior_ranking', return_value={}), \
         patch('app.camera_traps.species_proposals.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.species_proposals.close_ct_session'), \
         patch('app.camera_traps.database.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.database.close_ct_session'), \
         patch('app.camera_traps.species_admin.get_ct_engine', return_value=ct_session.get_bind()):
        yield ct_session


@pytest.fixture
def species(ct, make_ct_species):
    from app.camera_traps.models import Species
    fox = make_ct_species(scientific_name='Vulpes vulpes', common_name_ua='Лисиця', category='mammals')
    other = Species(id=-2, scientific_name='other', category='other', common_name_ua='Інший вид')
    ct.add(other)
    ct.commit()
    return fox, other


@pytest.fixture
def series(ct, make_ct_location, make_ct_observation, make_ct_photo):
    loc = make_ct_location(name='Публічна', visibility_level=0)
    obs = make_ct_observation(location=loc)
    make_ct_photo(observation=obs, captured_at=datetime(2025, 1, 1, 12, 0))
    make_ct_photo(observation=obs, captured_at=datetime(2025, 1, 1, 12, 1))
    return obs


@pytest.fixture
def voters(auth_client):
    return [auth_client(role='ct_verifier', username=f'verifier_{i}') for i in range(3)]


def _fresh_user():
    from flask import g
    g.pop('_login_user', None)


def _propose(cl, **body):
    _fresh_user()
    body.setdefault('category', 'birds')
    return cl.post(PROPOSE_URL, json=body)


def _vote(cl, obs, entries, **extra):
    _fresh_user()
    return cl.post(SUBMIT_URL, json=dict({'observation_id': obs.id, 'entries': entries}, **extra))


def _proposal_entry(pid):
    return {'species_id': -2, 'proposal_id': pid, 'quantity': 1, 'behaviors': []}


def _rows(ct, obs):
    from app.camera_traps.models import Identification, Photo
    return (ct.query(Identification).join(Photo)
            .filter(Photo.observation_id == obs.id).order_by(Identification.id).all())


# ── pure helpers ────────────────────────────────────────────────────────────

def test_parse_needs_a_name_and_a_group(app):
    with app.test_request_context():
        assert sp.parse_proposal({'category': 'birds'})[1]
        assert sp.parse_proposal({'common_name_ua': 'Крук', 'category': 'fish'})[1]
        values, error = sp.parse_proposal({'scientific_name': ' corvus  CORAX ', 'category': 'birds'})
    assert error is None
    assert values == {'common_name_ua': None, 'scientific_name': 'Corvus corax', 'category': 'birds'}


def test_name_matching_ignores_case_spaces_and_apostrophes():
    assert sp.matches({'common_name_ua': 'Кам’яна  куниця'}, "кам'яна куниця", None)
    assert sp.matches({'scientific_name': 'Corvus corax'}, None, 'corvus corax')
    assert not sp.matches({'common_name_ua': 'Крук'}, 'Ворона', 'Corvus cornix')


def _gbif(payload=None, exc=None):
    resp = MagicMock()
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return patch('app.camera_traps.species_proposals.requests.get',
                 side_effect=exc, return_value=None if exc else resp)


def test_gbif_species_match_fills_taxonomy(app):
    payload = {'matchType': 'EXACT', 'rank': 'SPECIES', 'canonicalName': 'Corvus corax',
               'kingdom': 'Animalia', 'phylum': 'Chordata', 'class': 'Aves',
               'order': 'Passeriformes', 'family': 'Corvidae', 'genus': 'Corvus'}
    with app.app_context(), _gbif(payload):
        out = sp.gbif_taxonomy('Corvus corax')
    assert out == {'kingdom': 'Animalia', 'phylum': 'Chordata', 'class': 'Aves',
                   'order_rank': 'Passeriformes', 'family': 'Corvidae', 'genus': 'Corvus',
                   'scientific_name': 'Corvus corax'}


@pytest.mark.parametrize('payload,exc', [
    ({'matchType': 'HIGHERRANK', 'rank': 'GENUS', 'genus': 'Corvus'}, None),
    ({'matchType': 'NONE'}, None),
    (None, requests.ConnectionError('down')),
])
def test_gbif_anything_but_a_species_leaves_the_form_alone(app, payload, exc):
    with app.app_context(), _gbif(payload, exc):
        assert sp.gbif_taxonomy('Corvus') == {}


# ── proposing ───────────────────────────────────────────────────────────────

def test_propose_creates_a_pending_proposal(ct, species, voters):
    from app.camera_traps.models import SpeciesProposal
    resp = _propose(voters[0], common_name_ua='Крук', scientific_name='Corvus corax')
    assert resp.status_code == 201
    data = resp.get_json()
    assert data['status'] == 'proposal' and data['value'] == f"p{data['proposal_id']}"
    assert data['label'] == 'Крук (Corvus corax)'
    p = ct.get(SpeciesProposal, data['proposal_id'])
    assert (p.status, p.category, p.species_id) == ('pending', 'birds', None)


def test_same_name_reuses_the_open_proposal(ct, species, voters):
    first = _propose(voters[0], common_name_ua='Крук').get_json()
    second = _propose(voters[1], common_name_ua=' крук ', category='other')
    assert second.status_code == 200
    assert second.get_json()['proposal_id'] == first['proposal_id']
    assert second.get_json()['reused'] is True


def test_a_species_already_in_the_list_is_returned_not_proposed(ct, species, voters):
    from app.camera_traps.models import SpeciesProposal
    fox, _ = species
    data = _propose(voters[0], scientific_name='vulpes vulpes', category='mammals').get_json()
    assert data['status'] == 'exists' and data['species_id'] == fox.id
    assert ct.query(SpeciesProposal).count() == 0


def test_open_proposals_per_person_are_capped(ct, species, voters):
    for i in range(sp.MAX_OPEN_PER_USER):
        assert _propose(voters[0], common_name_ua=f'Вид {i}').status_code == 201
    assert _propose(voters[0], common_name_ua='Ще один').status_code == 400
    assert _propose(voters[1], common_name_ua='Ще один').status_code == 201


def test_identify_page_lists_pending_proposals(ct, species, voters, auth_client):
    pid = _propose(voters[0], common_name_ua='Крук').get_json()['proposal_id']
    _fresh_user()
    html = voters[1].get(IDENTIFY_URL).get_data(as_text=True)
    assert f'value="p{pid}"' in html
    assert 'id="propose-species-toggle"' in html


# ── voting ──────────────────────────────────────────────────────────────────

def test_vote_for_a_proposal_is_stored_as_other_species(ct, species, series, voters):
    pid = _propose(voters[0], common_name_ua='Крук').get_json()['proposal_id']
    assert _vote(voters[0], series, [_proposal_entry(pid)]).status_code == 201
    assert _vote(voters[1], series, [_proposal_entry(pid)]).status_code == 201
    rows = _rows(ct, series)
    assert {(r.species_id, r.proposal_id) for r in rows} == {(-2, pid)}
    ct.expire_all()
    assert series.status == 'pending'  # "Other species" never closes a series


def test_two_species_outside_the_list_in_one_answer_are_refused(ct, species, series, voters):
    a = _propose(voters[0], common_name_ua='Крук').get_json()['proposal_id']
    b = _propose(voters[0], common_name_ua='Павук', category='other').get_json()['proposal_id']
    assert _vote(voters[0], series, [_proposal_entry(a), _proposal_entry(b)]).status_code == 400
    assert _rows(ct, series) == []


def test_unknown_proposal_is_refused(ct, species, series, voters):
    assert _vote(voters[0], series, [_proposal_entry(999)]).status_code == 400


def test_step_back_returns_the_proposal(ct, species, series, voters):
    pid = _propose(voters[0], common_name_ua='Крук').get_json()['proposal_id']
    _vote(voters[0], series, [_proposal_entry(pid)])
    from app.camera_traps.models import Identification
    mine = ct.query(Identification).first()
    assert mine.proposal_id == pid


# ── admin ───────────────────────────────────────────────────────────────────

def _admin(auth_client):
    return auth_client(role='admin', username='boss')


def test_admin_list_shows_pending_with_counts(ct, species, series, voters, auth_client):
    pid = _propose(voters[0], common_name_ua='Лисиця руда', scientific_name='Vulpes vulpes2',
                   category='mammals').get_json()['proposal_id']
    _vote(voters[0], series, [_proposal_entry(pid)])
    _fresh_user()
    html = _admin(auth_client).get(ADMIN_LIST_URL).get_data(as_text=True)
    assert f'id="proposal-{pid}"' in html
    assert 'Лисиця руда' in html


def test_merge_rewrites_votes_and_closes_the_series(ct, species, series, voters, auth_client):
    from app.camera_traps.models import SpeciesProposal
    fox, _ = species
    pid = _propose(voters[0], common_name_ua='Руда лисиця', category='mammals').get_json()['proposal_id']
    _vote(voters[0], series, [_proposal_entry(pid)])
    _vote(voters[1], series, [_proposal_entry(pid)])
    _fresh_user()
    resp = _admin(auth_client).post(f'/uk/camera-traps/admin/species/proposals/{pid}/merge',
                                    data={'species_id': fox.id})
    assert resp.status_code == 302
    ct.expire_all()
    assert {(r.species_id, r.proposal_id) for r in _rows(ct, series)} == {(fox.id, pid)}
    p = ct.get(SpeciesProposal, pid)
    assert (p.status, p.species_id) == ('merged', fox.id)
    assert series.status == 'completed'


def test_merge_keeps_one_row_when_the_person_named_both(ct, species, series, voters):
    fox, _ = species
    pid = _propose(voters[0], common_name_ua='Руда лисиця', category='mammals').get_json()['proposal_id']
    _vote(voters[0], series, [_proposal_entry(pid),
                              {'species_id': fox.id, 'quantity': 1, 'behaviors': []}])
    from app.camera_traps.models import SpeciesProposal
    p = ct.get(SpeciesProposal, pid)
    votes, _ = sp.resolve_proposal(ct, p, fox.id, 'merged', admin_id=1)
    ct.commit()
    assert votes == 2
    rows = _rows(ct, series)
    assert sorted((r.photo_id, r.species_id) for r in rows) == sorted(
        (ph.id, fox.id) for ph in series.photos)


def test_approve_creates_the_species_and_moves_votes(ct, species, series, voters, auth_client):
    from app.camera_traps.models import Species, SpeciesProposal
    pid = _propose(voters[0], common_name_ua='Крук', scientific_name='Corvus corax').get_json()['proposal_id']
    _vote(voters[0], series, [_proposal_entry(pid)])
    admin = _admin(auth_client)
    _fresh_user()
    with _gbif({'matchType': 'EXACT', 'rank': 'SPECIES', 'canonicalName': 'Corvus corax',
                'family': 'Corvidae', 'genus': 'Corvus'}):
        form = admin.get(f'/uk/camera-traps/admin/species/new?proposal={pid}').get_data(as_text=True)
    assert 'value="Corvus corax"' in form and 'Corvidae' in form
    assert f'name="proposal_id" value="{pid}"' in form

    _fresh_user()
    resp = admin.post('/uk/camera-traps/admin/species/new', data={
        'scientific_name': 'Corvus corax', 'common_name_ua': 'Крук', 'category': 'birds',
        'is_active': '1', 'proposal_id': str(pid)})
    assert resp.status_code == 302
    ct.expire_all()
    raven = ct.query(Species).filter_by(scientific_name='Corvus corax').one()
    assert ct.get(SpeciesProposal, pid).status == 'approved'
    assert {r.species_id for r in _rows(ct, series)} == {raven.id}


def test_reject_leaves_other_species(ct, species, series, voters, auth_client):
    from app.camera_traps.models import SpeciesProposal
    pid = _propose(voters[0], common_name_ua='Щось').get_json()['proposal_id']
    _vote(voters[0], series, [_proposal_entry(pid)])
    _fresh_user()
    _admin(auth_client).post(f'/uk/camera-traps/admin/species/proposals/{pid}/reject')
    ct.expire_all()
    assert ct.get(SpeciesProposal, pid).status == 'rejected'
    assert {r.species_id for r in _rows(ct, series)} == {-2}


def test_vote_from_a_stale_page_after_approval_goes_to_the_species(ct, species, series, voters):
    from app.camera_traps.models import SpeciesProposal
    fox, _ = species
    pid = _propose(voters[0], common_name_ua='Руда лисиця', category='mammals').get_json()['proposal_id']
    p = ct.get(SpeciesProposal, pid)
    p.status, p.species_id = 'merged', fox.id
    ct.commit()
    assert _vote(voters[1], series, [_proposal_entry(pid)]).status_code == 201
    assert {r.species_id for r in _rows(ct, series)} == {fox.id}


def test_proposal_routes_are_admin_only(ct, species, voters):
    pid = _propose(voters[0], common_name_ua='Крук').get_json()['proposal_id']
    _fresh_user()
    resp = voters[1].post(f'/uk/camera-traps/admin/species/proposals/{pid}/reject')
    assert resp.status_code in (302, 403)
    from app.camera_traps.models import SpeciesProposal
    assert ct.get(SpeciesProposal, pid).status == 'pending'


def test_proposal_form_starts_closed_and_can_close():
    """`.species-proposal-form {display: flex}` beats the [hidden] attribute,
    so the form stayed open and the toggle seemed dead (fixed 2026-12-08)."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1] / 'app' / 'camera_traps'
    css = (root / 'static' / 'css' / 'camera_traps.css').read_text(encoding='utf-8')
    assert '.species-proposal-form[hidden] { display: none; }' in css
    html = (root / 'templates' / 'identification.html').read_text(encoding='utf-8')
    assert 'id="propose-species-form" class="species-proposal-form" hidden' in html
