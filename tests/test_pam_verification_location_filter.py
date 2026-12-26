# SPDX-License-Identifier: AGPL-3.0-only
"""Location filter of the PAM verification page (2026-12-26).

The real endpoints on a throwaway Postgres (pgserver, dev only): the location
list follows the institution and the species, the picked locations narrow the
queue, the statistics and the other lists, and access rules still hold.
"""
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text

pgserver = pytest.importorskip('pgserver')

# Institution 1 owns A1 (public) and A2, institution 2 owns B1; "Shared" belongs to both.
DATA = """
CREATE TABLE species (species_id int PRIMARY KEY, scientific_name text, common_name_uk text,
    common_name_en text, class text, order_rank text, family text, required_role text, redbook2021 text);
CREATE TABLE institutions (id int PRIMARY KEY, name_uk text, name_en text);
CREATE TABLE locations (location_id int PRIMARY KEY, location_name text, location_name_en text,
    visibility_level int NOT NULL DEFAULT 1);
CREATE TABLE location_institutions (location_id int, institution_id int);
CREATE TABLE recordings (recording_id int PRIMARY KEY, location_id int, datetime_start timestamptz);
CREATE TABLE detections (detection_id int PRIMARY KEY, recording_id int, species_id int, start_s real);
CREATE TABLE segments (id bigint PRIMARY KEY, species_id int, recording_id int, detection_id int,
    status text DEFAULT 'pending', filename text, file_path text, confidence_level real DEFAULT 0.9,
    location_name text, recorded_date date DEFAULT '2026-05-01', recorded_time time DEFAULT '05:00',
    verification_count int DEFAULT 0, positive_verifications int DEFAULT 0, window_start_s real);
CREATE TABLE segment_verifications (segment_id bigint, user_id int, verification_result int);

INSERT INTO species VALUES (1, 'Parus major', 'Синиця велика', 'Great tit', 'Aves', 'Passeriformes', 'Paridae'),
                           (2, 'Bufo bufo', 'Ропуха сіра', 'Common toad', 'Amphibia', 'Anura', 'Bufonidae');
INSERT INTO institutions VALUES (1, 'Установа 1', 'Inst 1'), (2, 'Установа 2', 'Inst 2');
INSERT INTO locations VALUES (11, 'A1', 'A1 en', 0), (12, 'A2', NULL, 1), (21, 'B1', NULL, 1),
                             (31, 'Shared', NULL, 1), (41, 'Done', NULL, 0);
INSERT INTO location_institutions VALUES (11, 1), (12, 1), (21, 2), (31, 1), (31, 2), (41, 1);
INSERT INTO recordings (recording_id, location_id) VALUES (1, 11), (2, 12), (3, 21), (4, 31), (5, 41);
INSERT INTO segments (id, species_id, recording_id, status) VALUES
    (101, 1, 1, 'pending'), (102, 2, 1, 'pending'), (103, 1, 2, 'pending'),
    (104, 1, 3, 'pending'), (105, 2, 4, 'pending'), (106, 1, 5, 'completed'), (107, 1, NULL, 'pending');
"""


@pytest.fixture(scope='module')
def engine(tmp_path_factory):
    server = pgserver.get_server(tmp_path_factory.mktemp('pg'), cleanup_mode='stop')
    eng = create_engine(server.get_uri().replace('postgresql://', 'postgresql+psycopg2://'))
    with eng.begin() as c:
        c.exec_driver_sql(DATA)
    yield eng
    eng.dispose()
    server.cleanup()


@pytest.fixture
def api(engine, auth_client):
    """api('stats', role='admin', filter_location_ids=11) -> (status, json)."""
    clients = {}

    def call(endpoint, role='admin', lang='uk', **args):
        client = clients.setdefault(role, None) or auth_client(role=role)
        clients[role] = client
        with patch('app.pam.routes.get_pam_db_connection', side_effect=engine.connect):
            resp = client.get(f'/{lang}/api/verification/{endpoint}', query_string=args)
        return resp.status_code, resp.get_json()
    return call


def _ids(body, key):
    return [o['id'] for o in body[key]]


def test_locations_follow_the_institution(api):
    _, body = api('filter-options')
    assert _ids(body, 'locations') == [11, 12, 21, 31]          # nothing pending at 41
    assert _ids(api('filter-options', institution_ids=1)[1], 'locations') == [11, 12, 31]
    assert _ids(api('filter-options', institution_ids=2)[1], 'locations') == [21, 31]


def test_locations_follow_species_and_taxonomy(api):
    assert _ids(api('filter-options', species_id=2)[1], 'locations') == [11, 31]
    assert _ids(api('filter-options', class_name='Amphibia', institution_ids=2)[1], 'locations') == [31]


def test_location_narrows_species_but_not_institutions_or_itself(api):
    status, body = api('filter-options', institution_ids=1, filter_location_ids=12)
    assert status == 200
    assert _ids(body, 'species') == [1]
    assert _ids(body, 'classes') == ['Aves']
    assert _ids(body, 'locations') == [11, 12, 31]
    assert _ids(body, 'institutions') == [1, 2]


def test_location_names_follow_the_language(api):
    names = {o['id']: o['text'] for o in api('filter-options', lang='en')[1]['locations']}
    assert names[11] == 'A1 en'
    assert names[12] == 'A2'                                    # no English name


def test_next_segment_serves_only_the_location(api):
    for _ in range(8):                                          # the order is random
        status, body = api('next-segment', institution_ids=1, filter_location_ids=11)
        assert status == 200
        assert body['segment_id'] in (101, 102)
    assert api('next-segment', filter_location_ids=12)[1]['segment_id'] == 103
    assert api('next-segment', filter_location_ids=12, species_id=2)[0] == 404
    assert api('next-segment', institution_ids=2, filter_location_ids=12)[0] == 404


def test_several_locations(api):
    picked = '12,21'
    got = {api('next-segment', filter_location_ids=picked)[1]['segment_id'] for _ in range(20)}
    assert got == {103, 104}
    assert api('stats', filter_location_ids=picked)[1]['user_stats']['remaining_verifications'] == 2
    assert _ids(api('filter-options', filter_location_ids='12,31')[1], 'species') == [2, 1]


def test_location_goes_into_the_priority_queue(api, engine):
    """"Highest benefit" order: the location narrows the candidates."""
    from app.pam import verification_priorities as priorities
    seen = []
    real = priorities.ranking_ctes

    def spy(access_sql, conditions, **kwargs):
        seen.append(list(conditions))
        return real(access_sql, conditions, **kwargs)
    with patch('app.pam.routes.pam_priorities.ranking_ctes', side_effect=spy):
        status, body = api('next-segment', sort_by='benefit', filter_location_ids=12)
    assert any('r_loc.location_id = ANY(:filter_location_ids)' in c for c in seen[0])
    assert status == 200, body
    assert body['segment_id'] == 103


def test_stats_count_only_the_location(api, engine):
    api('stats')                                                # creates the user
    with engine.begin() as c:
        c.execute(text("DELETE FROM segment_verifications"))
    from app.models import User
    uid = User.query.filter_by(username='test_admin').one().id
    with engine.begin() as c:
        c.execute(text("INSERT INTO segment_verifications VALUES (101, :u, 1), (104, :u, 0)"), {'u': uid})
    try:
        whole = api('stats')[1]['user_stats']
        one = api('stats', filter_location_ids=11)[1]['user_stats']
    finally:
        with engine.begin() as c:
            c.execute(text("DELETE FROM segment_verifications"))
    assert (whole['total_verifications'], whole['remaining_verifications']) == (2, 4)
    assert (one['total_verifications'], one['positive_verifications'],
            one['negative_verifications'], one['remaining_verifications']) == (1, 1, 0, 1)


def test_location_filter_does_not_widen_access(api):
    """A verifier without an institution sees the public pool only."""
    _, body = api('filter-options', role='pam_verifier')
    assert _ids(body, 'locations') == [11]
    assert api('next-segment', role='pam_verifier', filter_location_ids=21)[0] == 404
    assert api('next-segment', role='pam_verifier', filter_location_ids=11)[0] == 200


@pytest.mark.parametrize('own, visible', [
    ([], {101, 102, 106}),                        # the public pool only
    ([1], {101, 102, 103, 105, 106}),             # public + own, shared location included
    ([2], {101, 102, 104, 105, 106}),
    ([1, 2], {101, 102, 103, 104, 105, 106}),     # 107 has no recording: never visible
])
def test_access_is_public_plus_own_institutions(engine, app, own, visible):
    from types import SimpleNamespace

    from app.pam import routes
    with patch.object(routes.pam_access, 'is_admin', return_value=False), \
            patch.object(routes.pam_access, 'allowed_institution_ids', return_value=own):
        sql, params = routes.segment_access_sql_for(SimpleNamespace(), 'x')
    with engine.connect() as c:
        got = set(c.execute(text(f"SELECT x.id FROM segments x WHERE {sql}"), params).scalars())
    assert got == visible


def test_page_lists_locations(engine, auth_client):
    client = auth_client(role='admin')
    with patch('app.pam.routes.get_pam_db_connection', side_effect=engine.connect), \
            patch('app.pam.spectro_routes.load_user_settings', return_value=None):
        resp = client.get('/uk/pam/verification/verify')
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert 'id="location-filter"' in html
    assert '<option value="12">A2</option>' in html
    assert '<option value="41">' not in html
