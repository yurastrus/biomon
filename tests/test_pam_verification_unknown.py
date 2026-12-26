# SPDX-License-Identifier: AGPL-3.0-only
"""Tests for the "don't know" verification vote, auto-discard, and the
institution filter on the verification queue."""
import json
from datetime import date, time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.pam.routes import _parse_id_list


# ── _parse_id_list ─────────────────────────────────────────────────────────────

def test_parse_id_list_basic():
    assert _parse_id_list('1,2,3') == [1, 2, 3]
    assert _parse_id_list('') == []
    assert _parse_id_list(None) == []
    assert _parse_id_list('1, x, 3,') == [1, 3]


# ── submit: "don't know" (result=2) + auto-discard ──────────────────────────────

def _submit_conn(unknown_votes, meaningful_votes, existing=None, status='pending', completed=False):
    """Mock PAM connection for the submit route."""
    conn = MagicMock()

    def _ex(sql, params=None):
        s = str(sql)
        res = MagicMock()
        if 'SELECT id, status FROM segments' in s:
            res.fetchone.return_value = (params['segment_id'], status)
        elif 'SELECT id FROM segment_verifications' in s:
            res.fetchone.return_value = existing
        elif "SELECT status = 'completed'" in s:
            res.scalar.return_value = completed
        elif 'FILTER (WHERE verification_result = 2)' in s:
            res.fetchone.return_value = SimpleNamespace(
                unknown_votes=unknown_votes, meaningful_votes=meaningful_votes)
        else:
            res.fetchone.return_value = None
        return res

    conn.execute.side_effect = _ex
    return conn


def _post_submit(auth_client, result, conn, role='admin'):
    # Default role='admin' bypasses the institution-access check so these tests
    # exercise the discard logic in isolation (access is covered separately).
    cl = auth_client(role=role)
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        return cl.post('/uk/api/verification/submit',
                       data=json.dumps({'segment_id': 42, 'verification_result': result}),
                       content_type='application/json')


def test_submit_unknown_accepted(auth_client):
    conn = _submit_conn(unknown_votes=1, meaningful_votes=0)
    resp = _post_submit(auth_client, 2, conn)
    body = json.loads(resp.data)
    assert resp.status_code == 200
    assert body['success'] and body['discarded'] is False


@pytest.mark.parametrize('completed', [True, False])
def test_submit_reports_whether_consensus_can_change_priorities(auth_client, completed):
    cl = auth_client(role='admin')
    conn = _submit_conn(0, 1, completed=completed)
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        response = cl.post('/uk/api/verification/submit', json={
            'segment_id': 42, 'verification_result': 1, 'check_priority': True,
        })

    assert response.status_code == 200
    assert response.json['priority_changed'] is completed
    conn.commit.assert_called_once()


def test_submit_unknown_triggers_discard_at_threshold(auth_client):
    conn = _submit_conn(unknown_votes=3, meaningful_votes=0)
    resp = _post_submit(auth_client, 2, conn)
    body = json.loads(resp.data)
    assert resp.status_code == 200 and body['discarded'] is True
    # a discard UPDATE must have been issued
    sqls = [str(c.args[0]) for c in conn.execute.call_args_list]
    assert any("UPDATE segments SET status = 'discarded'" in s for s in sqls)


def test_submit_unknown_no_discard_if_meaningful_votes_exist(auth_client):
    # 3 unknowns but also a real yes/no vote → must NOT discard
    conn = _submit_conn(unknown_votes=3, meaningful_votes=1)
    resp = _post_submit(auth_client, 2, conn)
    # Check the status first, as the sibling tests do. Any non-200 (403 from the
    # access check, 500 from the route's broad except) returns a body with no
    # 'discarded' key, so going straight to the payload failed with a bare
    # KeyError that said nothing about the cause — which is exactly what
    # happened when this test flaked once on 2026-08-28.
    assert resp.status_code == 200, f'unexpected response: {resp.data!r}'
    body = json.loads(resp.data)
    assert body['discarded'] is False, resp.data
    sqls = [str(c.args[0]) for c in conn.execute.call_args_list]
    assert not any('discarded' in s for s in sqls)


@pytest.mark.parametrize('status', ['pending', 'completed', 'discarded', 'archived'])
def test_correct_previous_vote(auth_client, status):
    cl = auth_client(role='admin')
    url = '/uk/api/verification/submit'
    with patch('app.pam.routes.get_pam_db_connection', return_value=_submit_conn(1, 0)):
        first = cl.post(url, json={'segment_id': 42, 'verification_result': 2})
    assert first.status_code == 200
    data = {'segment_id': 42, 'verification_result': 1,
            'correction_token': first.json['correction_token']}

    conn = _submit_conn(2, 1, existing=(7,), status=status)
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        assert cl.post(url, json={**data, 'segment_id': 43}).status_code == 409
        assert not conn.execute.called
        if status != 'pending':
            assert cl.post(url, json={'segment_id': 42, 'verification_result': 1}).status_code == 400
            conn.reset_mock()
        corrected = cl.post(url, json=data)

    if status == 'archived':
        assert corrected.status_code == 400
        assert not conn.commit.called
        return
    assert corrected.status_code == 200
    assert corrected.json['action'] == 'updated'
    assert corrected.json['discarded'] is False
    sqls = [str(call.args[0]) for call in conn.execute.call_args_list]
    update = next(sql for sql in sqls if 'UPDATE segment_verifications' in sql)
    assert 'WHERE segment_id = :segment_id AND user_id = :user_id' in update
    assert not any('INSERT INTO segment_verifications' in sql for sql in sqls)
    assert any("SET status = 'pending'" in sql for sql in sqls) == (status == 'discarded')
    conn.commit.assert_called_once()


def test_submit_rejects_invalid_result(auth_client):
    cl = auth_client(role='admin')
    conn = MagicMock()
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.post('/uk/api/verification/submit',
                       data=json.dumps({'segment_id': 42, 'verification_result': 5}),
                       content_type='application/json')
    assert resp.status_code == 400


def test_submit_denied_without_institution_access(auth_client):
    # A verifier with NO institutions must not verify any segment (403).
    conn = _submit_conn(unknown_votes=0, meaningful_votes=0)  # access SELECT → None
    resp = _post_submit(auth_client, 1, conn, role='pam_verifier')
    assert resp.status_code == 403


def test_next_segment_applies_access_baseline_for_non_admin(auth_client):
    # Non-admin with no institutions → access baseline narrows to public
    # locations (it used to deny everything; see the dedicated test below).
    cl = auth_client(role='pam_verifier')
    conn = MagicMock()
    captured = {}

    def _ex(sql, params=None):
        captured['sql'] = str(sql)
        res = MagicMock()
        res.fetchone.return_value = None
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        cl.get('/uk/api/verification/next-segment')

    assert 'l_pub.visibility_level = 0' in captured['sql']


# ── next-segment: institution filter ────────────────────────────────────────────

def test_next_segment_institution_filter_adds_join(auth_client):
    cl = auth_client(role='pam_verifier')
    conn = MagicMock()
    captured = {}

    def _ex(sql, params=None):
        captured['sql'] = str(sql)
        captured['params'] = params
        res = MagicMock()
        res.fetchone.return_value = None  # 404 path is fine; we inspect the SQL
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        cl.get('/uk/api/verification/next-segment?species_id=175345&institution_ids=3,4')

    assert 'location_institutions' in captured['sql']
    assert captured['params']['institution_ids'] == [3, 4]
    assert captured['params']['species_id'] == 175345


def test_next_segment_no_institution_filter_when_absent(auth_client):
    """No ?institution_ids → no *optional* institution filter.

    Asserted on the optional filter's own markers (`:institution_ids` and the
    `li` alias), not on the table name: the mandatory ACCESS baseline
    (`_segment_access_sql`, alias `li_acc`, param `:access_inst_ids`) joins the
    same table and MUST stay. The earlier version asserted
    `'location_institutions' not in sql`, which conflated the two — it only held
    while this verifier happened to have no institutions, and would have gone
    off if the access clause was ever exercised here.
    """
    cl = auth_client(role='pam_verifier')
    conn = MagicMock()
    captured = {}

    def _ex(sql, params=None):
        captured['sql'] = str(sql)
        captured['params'] = params or {}
        res = MagicMock()
        res.fetchone.return_value = None
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        cl.get('/uk/api/verification/next-segment')

    assert 'institution_ids' not in captured['params']
    assert 'li.institution_id' not in captured['sql']


# ── next-segment: ACCESS baseline (institution scoping, not a UI filter) ────────
# SEC: a verifier must never be served segments outside their own institutions,
# with or without a UI filter. These two tests pin both halves of that.

def test_next_segment_access_baseline_scopes_verifier_to_own_institutions(
        auth_client, db_session):
    from app.models import Institution, UserInstitution

    inst = Institution(name_uk='Тестова установа', code='TST-ACC')
    db_session.add(inst)
    db_session.flush()

    cl = auth_client(role='pam_verifier', username='verifier_with_inst')
    from app.models import User
    user = db_session.query(User).filter_by(username='verifier_with_inst').one()
    db_session.add(UserInstitution(user_id=user.id, institution_id=inst.id, can_view_ct=True, can_view_pam=True))
    db_session.commit()

    conn = MagicMock()
    captured = {}

    def _ex(sql, params=None):
        captured['sql'] = str(sql)
        captured['params'] = params or {}
        res = MagicMock()
        res.fetchone.return_value = None
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        cl.get('/uk/api/verification/next-segment')

    # The access clause is present and bound to this user's institutions only,
    # OR-ed with the public-locations branch that every verifier gets.
    assert 'li_acc.institution_id' in captured['sql']
    assert 'l_pub.visibility_level = 0' in captured['sql']
    assert captured['params']['access_inst_ids'] == [inst.id]
    # And no optional UI filter leaked in.
    assert 'institution_ids' not in captured['params']


def test_next_segment_access_baseline_gives_public_pool_without_institutions(
        auth_client):
    """A verifier with no institution link gets the PUBLIC pool — and only it.

    Superseded the earlier "must match nothing (FALSE)" rule when self-service
    registration landed: an approved self-registered verifier is deliberately
    created with no institution, and public locations
    (``locations.visibility_level = 0``) are exactly what their approval grants.
    Institution-owned segments still require an institution link.
    """
    cl = auth_client(role='pam_verifier', username='verifier_no_inst')
    conn = MagicMock()
    captured = {}

    def _ex(sql, params=None):
        captured['sql'] = str(sql)
        captured['params'] = params or {}
        res = MagicMock()
        res.fetchone.return_value = None
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        cl.get('/uk/api/verification/next-segment')

    assert 'l_pub.visibility_level = 0' in captured['sql']
    assert 'li_acc.institution_id' not in captured['sql']
    assert 'access_inst_ids' not in captured['params']


# ── filter-options (mutual cascade) ─────────────────────────────────────────────

def _mapping_result(rows):
    res = MagicMock()
    res.mappings.return_value.fetchall.return_value = rows
    return res


def test_filter_options_returns_species_and_institutions(auth_client):
    cl = auth_client(role='admin')  # admin: no institution restriction
    conn = MagicMock()

    def _ex(sql, params=None):
        s = str(sql)
        if 'FROM segments seg' in s and 'JOIN species s' in s:
            return _mapping_result([{'species_id': 5, 'scientific_name': 'Bufo bufo',
                                     'common_name_uk': 'Ропуха', 'common_name_en': 'Toad'}])
        return _mapping_result([{'id': 3, 'name_uk': 'Установа А', 'name_en': 'Inst A',
                                 'location_id': 9, 'location_name': 'A1', 'location_name_en': None}])
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/api/verification/filter-options?institution_ids=3')
    body = json.loads(resp.data)
    assert resp.status_code == 200
    assert body['species'][0]['id'] == 5
    assert body['institutions'][0]['id'] == 3


def test_filter_options_species_query_filtered_by_institution(auth_client):
    cl = auth_client(role='admin')
    conn = MagicMock()
    seen = []

    def _ex(sql, params=None):
        seen.append((str(sql), params))
        if 'JOIN species s' in str(sql):
            return _mapping_result([])
        return _mapping_result([])
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        cl.get('/uk/api/verification/filter-options?institution_ids=3,4')

    species_sql = next(s for s, p in seen if 'SELECT DISTINCT s.species_id' in s)
    assert 'location_institutions' in species_sql


def test_filter_options_institutions_public_for_verifier_without_institution(auth_client):
    """A verifier with no institution is offered institutions of PUBLIC
    locations (their queue is the public pool), not an empty list (2026-11-27)."""
    cl = auth_client(role='pam_verifier')
    conn = MagicMock()
    seen = []

    def _ex(sql, params=None):
        seen.append((str(sql), params))
        if 'JOIN species s' in str(sql):
            return _mapping_result([])
        return _mapping_result([{'id': 1, 'name_uk': 'ПЗ Розточчя', 'name_en': 'RSNR',
                                 'location_id': 9, 'location_name': 'A1', 'location_name_en': None}])
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/api/verification/filter-options')
    body = json.loads(resp.data)
    assert resp.status_code == 200
    assert [i['id'] for i in body['institutions']] == [1]
    inst_sql = next(s for s, p in seen if 'SELECT DISTINCT i.id' in s)
    assert 'l_pub.visibility_level = 0' in inst_sql
    assert 'access_inst_ids' not in inst_sql


# ── taxonomic class filter (next-segment, stats, cascade) ───────────────────────

def test_next_segment_taxonomy_filters_add_conditions(auth_client):
    cl = auth_client(role='admin')  # admin bypasses access baseline → clean SQL
    conn = MagicMock()
    captured = {}

    def _ex(sql, params=None):
        captured['sql'] = str(sql)
        captured['params'] = params
        res = MagicMock()
        res.fetchone.return_value = None
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        cl.get('/uk/api/verification/next-segment?class_name=Aves'
               '&order_name=Passeriformes&family_name=Paridae')

    assert 's.class = :class_name' in captured['sql']
    assert 's.order_rank = :order_name' in captured['sql']
    assert 's.family = :family_name' in captured['sql']
    assert captured['params']['class_name'] == 'Aves'
    assert captured['params']['order_name'] == 'Passeriformes'
    assert captured['params']['family_name'] == 'Paridae'


def test_next_segment_no_class_condition_when_absent(auth_client):
    cl = auth_client(role='admin')
    conn = MagicMock()
    captured = {}

    def _ex(sql, params=None):
        captured['sql'] = str(sql)
        res = MagicMock()
        res.fetchone.return_value = None
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        cl.get('/uk/api/verification/next-segment')

    assert 's.class = :class_name' not in captured['sql']


def test_filter_options_returns_taxonomy(auth_client):
    cl = auth_client(role='admin')
    conn = MagicMock()

    def _ex(sql, params=None):
        s = str(sql)
        result = _mapping_result([])
        for column, name in [('class', 'Aves'), ('order_rank', 'Passeriformes'), ('family', 'Paridae')]:
            if f'SELECT DISTINCT s.{column}' in s:
                result.scalars.return_value = [name]
        return result
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/api/verification/filter-options')
    body = json.loads(resp.data)
    assert resp.status_code == 200
    assert body['classes'] == [{'id': 'Aves', 'text': 'Aves'}]
    assert body['orders'] == [{'id': 'Passeriformes', 'text': 'Passeriformes'}]
    assert body['families'] == [{'id': 'Paridae', 'text': 'Paridae'}]


def test_filter_options_cascade_excludes_only_its_own_selection(auth_client):
    cl = auth_client(role='admin')
    conn = MagicMock()
    seen = []

    def _ex(sql, params=None):
        seen.append((str(sql), params))
        return _mapping_result([])
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/api/verification/filter-options?class_name=Aves'
                      '&order_name=Passeriformes&family_name=Paridae&species_id=5&institution_ids=3')

    assert resp.status_code == 200
    filters = {
        'class_name': 'class = :class_name',
        'order_name': 'order_rank = :order_name',
        'family_name': 'family = :family_name',
        'species_id': 'seg.species_id = :species_id',
        'inst_ids': 'li.institution_id = ANY(:inst_ids)',
    }
    for selector, own_filter in [
        ('SELECT DISTINCT s.class', 'class_name'),
        ('SELECT DISTINCT s.order_rank', 'order_name'),
        ('SELECT DISTINCT s.family', 'family_name'),
        ('SELECT DISTINCT s.species_id', 'species_id'),
        ('SELECT DISTINCT i.id', 'inst_ids'),
    ]:
        sql, params = next((sql, params) for sql, params in seen if selector in sql)
        for key, predicate in filters.items():
            assert (key in params) == (key != own_filter)
            assert (predicate in sql) == (key != own_filter)


def test_stats_taxonomy_filters_apply_to_every_query(auth_client):
    cl = auth_client(role='admin')
    conn = MagicMock()
    seen = []

    def _ex(sql, params=None):
        seen.append((str(sql), params))
        res = MagicMock()
        res.fetchone.return_value = SimpleNamespace(
            total_verifications=0, positive_verifications=0,
            negative_verifications=0, skipped_verifications=0)
        res.scalar.return_value = 0
        res.fetchall.return_value = []
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/api/verification/stats?class_name=Aves'
                      '&order_name=Passeriformes&family_name=Paridae')

    assert resp.status_code == 200
    assert len(seen) == 3
    for sql, params in seen:
        assert ('SELECT species_id FROM species WHERE class = :class_name'
                ' AND order_rank = :order_name AND family = :family_name') in sql
        assert params['class_name'] == 'Aves'
        assert params['order_name'] == 'Passeriformes'
        assert params['family_name'] == 'Paridae'


def test_stats_institution_filter_applies_to_every_query(auth_client):
    """With an institution selected, Total/Positive/Negative and the per-species
    rows narrow too, not only Remaining (bug until 2026-11-25: on prod the
    history cards showed 2489 answers while that institution had 2112)."""
    cl = auth_client(role='admin')
    conn = MagicMock()
    seen = []

    def _ex(sql, params=None):
        seen.append((str(sql), params))
        res = MagicMock()
        res.fetchone.return_value = SimpleNamespace(
            total_verifications=0, positive_verifications=0,
            negative_verifications=0, skipped_verifications=0)
        res.scalar.return_value = 0
        res.fetchall.return_value = []
        return res
    conn.execute.side_effect = _ex

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/api/verification/stats?institution_ids=1&species_id=103')

    assert resp.status_code == 200
    assert len(seen) == 3
    for sql, params in seen:
        assert 'li.institution_id = ANY(:institution_ids)' in sql
        assert 'seg.species_id = :species_id' in sql
        assert params['institution_ids'] == [1]


# ── next-segment: bilingual location from the locations registry ─────────────────

def _next_segment_row(loc_uk, loc_en, seg_loc='FILE_LOC', rights='Установа'):
    """A full next-segment result tuple (14 cols): ...seg.location_name(3)...,
    l.location_name(10, uk), l.location_name_en(11, en), rights_holder(12), window_start_s(13)."""
    return (
        7, 'seg.wav', 0.912, seg_loc,
        date(2024, 10, 11), time(10, 51, 2), '/path/seg.wav',
        'Pelobates fuscus', 'Часничниця', 'Common spadefoot toad',
        loc_uk, loc_en, rights, None,
    )


def _next_segment_conn(row):
    conn = MagicMock()

    def _ex(sql, params=None):
        res = MagicMock()
        res.fetchone.return_value = row
        return res
    conn.execute.side_effect = _ex
    return conn


def test_next_segment_location_from_registry_uk(auth_client):
    cl = auth_client(role='admin')
    conn = _next_segment_conn(_next_segment_row('Дніпро', 'Dnipro'))
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/api/verification/next-segment')
    assert json.loads(resp.data)['location_name'] == 'Дніпро'


def test_next_segment_location_from_registry_en(auth_client):
    cl = auth_client(role='admin')
    conn = _next_segment_conn(_next_segment_row('Дніпро', 'Dnipro'))
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/en/api/verification/next-segment')
    assert json.loads(resp.data)['location_name'] == 'Dnipro'


def test_next_segment_location_en_falls_back_to_uk(auth_client):
    # English UI but no English registry name → fall back to the UK registry name.
    cl = auth_client(role='admin')
    conn = _next_segment_conn(_next_segment_row('Дніпро', None))
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/en/api/verification/next-segment')
    assert json.loads(resp.data)['location_name'] == 'Дніпро'


def test_next_segment_location_falls_back_to_filename_when_unlinked(auth_client):
    # No registry link (LEFT JOIN → NULLs) → the filename-parsed name is used.
    cl = auth_client(role='admin')
    conn = _next_segment_conn(_next_segment_row(None, None, seg_loc='DAY'))
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = cl.get('/uk/api/verification/next-segment')
    assert json.loads(resp.data)['location_name'] == 'DAY'
