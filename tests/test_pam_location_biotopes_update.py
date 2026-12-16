"""Editing a PAM location saves its biotopes (fixed 2026-12-16).

Until then /pam/api/update-location ignored ``biotope_ids``: the page said
"Оновлено", but after a reload the location was yellow (no biotope) again.
"""
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def admin(auth_client):
    return auth_client(role='admin')


def _conn(known_biotopes=(17, 18)):
    conn = MagicMock()

    def execute(sql, params=None):
        result = MagicMock()
        if 'FROM biotopes WHERE id = ANY' in str(sql):
            result.__iter__.return_value = iter(
                [(b,) for b in params['ids'] if b in known_biotopes])
        return result
    conn.execute.side_effect = execute
    return conn


def _update(client, conn, payload):
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn), \
            patch('app.pam.routes._user_can_edit_pam_location', return_value=True):
        return client.post('/uk/pam/api/update-location/512', json=payload)


def _sql(conn):
    return [(str(c.args[0]), c.args[1] if len(c.args) > 1 else None)
            for c in conn.execute.call_args_list]


def test_update_replaces_the_biotopes(admin):
    conn = _conn()
    resp = _update(admin, conn, {'name': 'Верхутка-1', 'institution_ids': [32],
                                 'biotope_ids': [17]})
    assert resp.status_code == 200 and resp.get_json()['success']
    sql = _sql(conn)
    delete = ('DELETE FROM location_biotopes WHERE location_id = :id', {'id': 512})
    insert = ('INSERT INTO location_biotopes (location_id, biotope_id) VALUES (:l_id, :b_id)',
              [{'l_id': 512, 'b_id': 17}])
    assert delete in sql and insert in sql
    assert sql.index(delete) < sql.index(insert)


def test_update_with_an_empty_list_clears_the_biotopes(admin):
    conn = _conn()
    _update(admin, conn, {'name': 'X', 'institution_ids': [32], 'biotope_ids': []})
    sql = [s for s, _ in _sql(conn)]
    assert 'DELETE FROM location_biotopes WHERE location_id = :id' in sql
    assert not any(s.startswith('INSERT INTO location_biotopes') for s in sql)


def test_update_without_the_field_leaves_the_biotopes(admin):
    conn = _conn()
    _update(admin, conn, {'name': 'X', 'institution_ids': [32]})
    assert not any('location_biotopes' in s for s, _ in _sql(conn))


@pytest.mark.parametrize('bad', [[99], ['abc']])
def test_update_rejects_unknown_biotopes(admin, bad):
    conn = _conn()
    resp = _update(admin, conn, {'name': 'X', 'institution_ids': [32], 'biotope_ids': bad})
    assert resp.status_code == 400
    assert not any(s.startswith(('UPDATE', 'DELETE', 'INSERT')) for s, _ in _sql(conn))
