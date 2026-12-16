# SPDX-License-Identifier: AGPL-3.0-only
"""Ecoregion as a property of the PAM location (2026-12-16).

Pure logic (backfill plan, scope selection), the 0014 migration and the
region filter on a throwaway PostgreSQL (needs the dev package ``pgserver``,
skipped without it), and the region field of /pam/manage-locations.
"""
import os
import shutil
import tempfile
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, text

from app.pam.ecoregions import (ScopeSelection, code_for_institutions, plan_backfill,
                                selection_condition, split_selection)

MIGRATION = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                         '0014_location_ecoregions.sql')
CODES = {'Розточчя': 'roztochia', 'Мале Полісся': 'male_polissia', 'Полісся': 'polissia'}


# ------------------------------------------------------------------ pure logic

def test_backfill_takes_the_one_region_the_institutions_agree_on():
    plan = plan_backfill(
        {1: [10], 2: [10, 11], 3: [10, 12], 4: [13], 5: [], 6: [14]},
        {10: 'Розточчя', 11: 'Розточчя', 12: 'Полісся', 13: None, 14: 'Атлантида'},
        CODES)
    assert plan.assign == {1: 'roztochia', 2: 'roztochia'}
    assert plan.conflicts == {3: ['Полісся', 'Розточчя']}
    assert plan.no_region == [4, 5]
    assert plan.unknown_names == {'Атлантида'}


def test_code_for_institutions_needs_a_single_region():
    inst = lambda region: SimpleNamespace(ecoregion_uk=region)
    assert code_for_institutions([inst('Розточчя'), inst(None)], CODES) == 'roztochia'
    assert code_for_institutions([inst('Розточчя'), inst('Полісся')], CODES) is None
    assert code_for_institutions([], CODES) is None


def test_selection_condition_is_a_union_with_its_own_params():
    sql, params = selection_condition(ScopeSelection((3,), ('male_polissia',)), prefix='x')
    assert ' OR ' in sql and 'li_x.institution_id = ANY(:x_inst_ids)' in sql
    assert 'l.ecoregion_code IN' in sql
    assert params == {'x_inst_ids': [3], 'x_regions': ['male_polissia']}
    assert selection_condition(ScopeSelection((), ())) == (None, {})


def test_split_selection_keeps_the_no_match_marker():
    assert split_selection('-1') == ([-1], [])
    assert split_selection('2,5') == ([2, 5], [])
    assert split_selection(ScopeSelection((1,), ('steppe',))) == ([1], ['steppe'])
    assert split_selection(None) == ([], [])


# ------------------------------------------------- the filter on real PostgreSQL

SCHEMA = """
CREATE TABLE locations (
    location_id serial PRIMARY KEY, location_name text, visibility_level int DEFAULT 1);
CREATE TABLE location_institutions (location_id int, institution_id int);
"""


@pytest.fixture(scope='module')
def engine():
    pgserver = pytest.importorskip('pgserver')   # only these tests need it
    root = tempfile.mkdtemp(prefix='pameco_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    eng = create_engine(srv.get_uri())
    with eng.begin() as c:
        c.exec_driver_sql(SCHEMA)
        migration = open(MIGRATION, encoding='utf-8').read()
        c.exec_driver_sql(migration)
        c.exec_driver_sql(migration)   # idempotent
        # 1: project 32 in Roztochia; 2: project 32, really in Male Polissia
        # (the Plyashivka case); 3: reserve 1 in Roztochia; 4: no region yet.
        c.exec_driver_sql("""
            INSERT INTO locations (location_id, location_name, ecoregion_code) VALUES
                (1, 'Брюховичі-1', 'roztochia'), (2, 'Пляшівка-1', 'male_polissia'),
                (3, 'Заповідник', 'roztochia'), (4, 'Нова', NULL);
            INSERT INTO location_institutions VALUES (1, 32), (2, 32), (3, 1), (4, 32);
        """)
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


def _ids(engine, selection, user_inst_ids=None, is_admin=True):
    from app.pam.utils import get_institution_filter
    cond, params = get_institution_filter(user_inst_ids, is_admin, selected_inst_id=selection)
    with engine.connect() as c:
        return sorted(r[0] for r in c.execute(
            text(f"SELECT l.location_id FROM locations l WHERE {cond}"), params))


@pytest.mark.integration
def test_migration_seeds_the_regions(engine):
    with engine.connect() as c:
        rows = dict(c.execute(text("SELECT code, name_uk FROM ecoregions")).fetchall())
    assert rows['male_polissia'] == 'Мале Полісся' and len(rows) == 5


@pytest.mark.integration
def test_region_selects_locations_not_institutions(engine):
    assert _ids(engine, ScopeSelection((), ('male_polissia',))) == [2]
    assert _ids(engine, ScopeSelection((), ('roztochia',))) == [1, 3]


@pytest.mark.integration
def test_region_name_from_old_links_still_works(engine):
    assert _ids(engine, ScopeSelection((), ('Мале Полісся',))) == [2]


@pytest.mark.integration
def test_region_and_institution_are_a_union(engine):
    assert _ids(engine, ScopeSelection((1,), ('male_polissia',))) == [2, 3]


@pytest.mark.integration
def test_unknown_region_matches_nothing(engine):
    assert _ids(engine, ScopeSelection((), ('atlantis',))) == []


@pytest.mark.integration
def test_region_never_widens_access(engine):
    # A visitor of institution 1 only: Male Polissia holds a location of project 32.
    assert _ids(engine, ScopeSelection((), ('male_polissia',)),
                user_inst_ids=[1], is_admin=False) == []


@pytest.mark.integration
def test_plain_institution_pick_is_unchanged(engine):
    assert _ids(engine, '32') == [1, 2, 4]


# ------------------------------------------------ /pam/manage-locations region field

@pytest.fixture
def admin(auth_client):
    return auth_client(role='admin')


def _conn_with_known_regions(known=('male_polissia',)):
    conn = MagicMock()

    def execute(sql, params=None):
        result = MagicMock()
        if 'FROM ecoregions WHERE code' in str(sql):
            result.fetchone.return_value = (1,) if params['c'] in known else None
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


def test_update_saves_the_region(admin):
    conn = _conn_with_known_regions()
    resp = _update(admin, conn, {'name': 'Пляшівка-1', 'institution_ids': [32],
                                 'ecoregion_code': 'male_polissia'})
    assert resp.status_code == 200 and resp.get_json()['success']
    assert ('UPDATE locations SET ecoregion_code = :c WHERE location_id = :id',
            {'c': 'male_polissia', 'id': 512}) in _sql(conn)


def test_update_clears_the_region(admin):
    conn = _conn_with_known_regions()
    _update(admin, conn, {'name': 'X', 'institution_ids': [32], 'ecoregion_code': ''})
    assert ('UPDATE locations SET ecoregion_code = :c WHERE location_id = :id',
            {'c': None, 'id': 512}) in _sql(conn)


def test_update_without_the_field_leaves_the_region(admin):
    conn = _conn_with_known_regions()
    _update(admin, conn, {'name': 'X', 'institution_ids': [32]})
    assert not any('ecoregion_code' in sql for sql, _ in _sql(conn))


def test_update_rejects_an_unknown_region(admin):
    conn = _conn_with_known_regions()
    resp = _update(admin, conn, {'name': 'X', 'institution_ids': [32], 'ecoregion_code': 'atlantis'})
    assert resp.status_code == 400
    assert not any(sql.startswith('UPDATE') for sql, _ in _sql(conn))


def test_create_defaults_the_region_to_the_institutions_one(admin, db_session):
    from app.models import Institution
    inst = Institution(name_uk='Проєкт', code='ECO-PRJ', ecoregion_uk='Мале Полісся')
    db_session.add(inst)
    db_session.commit()

    conn = MagicMock()

    def execute(sql, params=None):
        result = MagicMock()
        if 'SELECT code, name_uk FROM ecoregions' in str(sql):
            result.fetchall.return_value = [SimpleNamespace(code='male_polissia', name_uk='Мале Полісся')]
        result.fetchone.return_value = (77,)
        return result
    conn.execute.side_effect = execute

    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = admin.post('/uk/pam/api/location/create', json={
            'name': 'Нова', 'lat': 50.0, 'lon': 24.9, 'institution_ids': [inst.id]})
    assert resp.status_code == 200
    assert resp.get_json()['ecoregion_code'] == 'male_polissia'
    insert = next(p for s, p in _sql(conn) if 'INSERT INTO locations' in s)
    assert insert['ecoregion_code'] == 'male_polissia'


def test_create_keeps_the_region_the_form_sent(admin):
    conn = _conn_with_known_regions(known=('roztochia',))
    conn.execute.side_effect = None
    conn.execute.return_value.fetchone.return_value = (1,)
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn):
        resp = admin.post('/uk/pam/api/location/create', json={
            'name': 'Нова', 'lat': 50.0, 'lon': 24.9, 'institution_ids': [1],
            'ecoregion_code': 'roztochia'})
    assert resp.status_code == 200
    insert = next(p for s, p in _sql(conn) if 'INSERT INTO locations' in s)
    assert insert['ecoregion_code'] == 'roztochia'


def test_form_offers_the_regions(admin):
    from tests.test_pam_locations import _make_pam_manage_conn
    conn = _make_pam_manage_conn()
    with patch('app.pam.routes.get_pam_db_connection', return_value=conn), \
            patch('app.pam.routes.all_ecoregions',
                  return_value=[{'id': 'male_polissia', 'text': 'Мале Полісся'}]):
        body = admin.get('/uk/pam/manage-locations').get_data(as_text=True)
    assert 'id="ecoregion-select"' in body
    assert '<option value="male_polissia">Мале Полісся</option>' in body
