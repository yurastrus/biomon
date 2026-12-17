# SPDX-License-Identifier: AGPL-3.0-only
"""Coordinate quality of CT and PAM locations (coord_quality.py, 2026-12-17).

* the rule (exact AND uncertainty <= limit) in Python and SQL, CT/PAM parity;
* every existing location (20 m, exact) passes every filter, so no result changes;
* DDL on a throwaway PostgreSQL (pgserver, optional): idempotent, defaults, checks;
* create/update location API: presets, manual metres, centroid from the table,
  duplicates allowed only for centroids;
* territory centroid geometry (scripts/build_territory_centroids.py);
* spatial readers: gap page, report maps, biotope auto-assignment, SDM, exports.
"""
import shutil
import tempfile
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from app.camera_traps import coord_quality as ct_cq
from app.pam import coord_quality as pam_cq


# ─── The rule ─────────────────────────────────────────────────────────────────

def test_legacy_location_is_precise_everywhere():
    assert ct_cq.is_precise('exact', 20)
    assert ct_cq.is_precise(None, None)               # row read before the columns
    assert ct_cq.is_precise('exact', 20, max_m=25)    # biotopes at radius 100 → 25 m
    assert ct_cq.LEGACY_UNCERTAINTY_M == 20


def test_centroid_and_coarse_points_are_not_precise():
    assert not ct_cq.is_precise('territory_centroid', 20)
    assert not ct_cq.is_precise('exact', 251)
    assert ct_cq.is_precise('exact', 250)


def test_limit_is_a_quarter_of_the_cell():
    assert ct_cq.max_for_cell(1000) == 250
    assert ct_cq.max_for_cell(10000) == 2500
    assert ct_cq.SPATIAL_MAX_UNCERTAINTY_M == 250


def test_precise_sql_casts_the_limit():
    sql = ct_cq.precise_sql('l', '300')
    assert sql == "(l.coordinate_category = 'exact' AND l.coordinate_uncertainty_m <= 300)"
    assert ct_cq.precise_sql('', 100).startswith("(coordinate_category")


@pytest.mark.parametrize('raw,expected', [('20', 20), (' 35 ', 35), ('40.0', 40), (7, 7)])
def test_parse_uncertainty_accepts_whole_metres(raw, expected):
    assert ct_cq.parse_uncertainty(raw) == expected


@pytest.mark.parametrize('raw', ['', None, '0', '-5', '2.5', 'abc', '500001'])
def test_parse_uncertainty_rejects(raw):
    with pytest.raises((ValueError, TypeError)):
        ct_cq.parse_uncertainty(raw)


def test_ct_and_pam_copies_agree():
    for name in ('UNCERTAINTY', 'CATEGORY', 'CATEGORY_EXACT', 'CATEGORY_CENTROID',
                 'LEGACY_UNCERTAINTY_M', 'MAX_UNCERTAINTY_M', 'SPATIAL_MAX_UNCERTAINTY_M',
                 'GEOREFERENCE_SOURCES'):
        assert getattr(ct_cq, name) == getattr(pam_cq, name), name
    assert ct_cq.precise_sql('l', 250) == pam_cq.precise_sql('l', 250)


def test_exact_georeference_text_is_the_old_one():
    assert ct_cq.georeference_source('exact') == 'GPS (smartphone)'
    assert ct_cq.georeference_source(None) == 'GPS (smartphone)'
    assert 'centroid' in ct_cq.georeference_source('territory_centroid').lower()


def test_js_limits_match_python():
    import os
    path = os.path.join(os.path.dirname(__file__), '..', 'app', 'camera_traps', 'static', 'js',
                        'coord_quality.js')
    src = open(path, encoding='utf-8').read()
    assert f'SPATIAL_MAX_M = {ct_cq.SPATIAL_MAX_UNCERTAINTY_M}' in src
    assert f'n > {ct_cq.MAX_UNCERTAINTY_M}' in src
    for key, metres, _label in ct_cq.PRESETS:
        if metres is not None:
            assert f'{key}: {metres}' in src


# ─── DDL on PostgreSQL ────────────────────────────────────────────────────────

@pytest.fixture(scope='module')
def pg():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine
    root = tempfile.mkdtemp(prefix='coordquality_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    eng = create_engine(srv.get_uri())
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.mark.parametrize('cq', [ct_cq, pam_cq], ids=['ct', 'pam'])
def test_ddl_is_idempotent_and_fills_legacy_values(pg, cq):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError
    with pg.begin() as c:
        c.exec_driver_sql('DROP TABLE IF EXISTS locations CASCADE')
        c.exec_driver_sql('DROP TABLE IF EXISTS territory_centroids CASCADE')
        c.exec_driver_sql('CREATE TABLE locations (id SERIAL PRIMARY KEY, name TEXT)')
        c.exec_driver_sql("INSERT INTO locations (name) VALUES ('old 1'), ('old 2')")
        for _ in range(2):
            for stmt in cq.ddl_statements():
                c.execute(text(stmt))
    with pg.connect() as c:
        rows = c.execute(text(
            'SELECT coordinate_category, coordinate_uncertainty_m FROM locations')).fetchall()
        assert rows == [('exact', 20), ('exact', 20)]
        has_table = c.execute(text("SELECT to_regclass('public.territory_centroids') IS NOT NULL")).scalar()
        assert has_table == (cq is ct_cq)
    for bad in ("UPDATE locations SET coordinate_uncertainty_m = 0",
                "UPDATE locations SET coordinate_category = 'guess'"):
        with pytest.raises(IntegrityError):
            with pg.begin() as c:
                c.exec_driver_sql(bad)


def test_pam_migration_file_matches_ddl():
    import os
    path = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                        '0017_coordinate_quality.sql')
    sql = open(path, encoding='utf-8').read()
    assert 'coordinate_uncertainty_m integer NOT NULL DEFAULT 20' in sql
    assert "coordinate_category text NOT NULL DEFAULT 'exact'" in sql
    assert "('exact', 'territory_centroid')" in sql


# ─── Location API ─────────────────────────────────────────────────────────────

@pytest.fixture
def parks(db_session):
    from app.models import Institution
    a = Institution(name_uk='Парк А', name_en='Park A', code='PA')
    b = Institution(name_uk='Парк Б', name_en='Park B', code='PB')
    db_session.add_all([a, b])
    db_session.commit()
    return a, b


@pytest.fixture
def manager(db_session, make_user, parks):
    from app.models import UserInstitution
    a, _b = parks
    u = make_user(username='cq_manager', roles=('manager',))
    u.institution_links.append(UserInstitution(institution_id=a.id, can_view_ct=True,
                                               can_manage_ct=True))
    db_session.commit()
    return u


@pytest.fixture
def client_as(app, db_session):
    def _as(user):
        from flask import g
        g.pop('_login_user', None)
        cl = app.test_client()
        with cl.session_transaction() as s:
            s['_user_id'] = str(user.id)
            s['_fresh'] = True
        return cl
    return _as


@pytest.fixture(autouse=True)
def _ct_db(ct_session):
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'):
        yield


@pytest.fixture
def centroids(ct_session, parks):
    from app.camera_traps.models import TerritoryCentroid
    TerritoryCentroid.__table__.create(bind=ct_session.get_bind(), checkfirst=True)
    a, b = parks
    ca = TerritoryCentroid(institution_id=a.id, part_name='Парк А, масив 1',
                           latitude=Decimal('48.16688'), longitude=Decimal('24.35945'),
                           uncertainty_m=18600, area_km2=Decimal('271.4'))
    cb = TerritoryCentroid(institution_id=b.id, part_name='Парк Б',
                           latitude=Decimal('51.0'), longitude=Decimal('25.0'),
                           uncertainty_m=5000)
    ct_session.add_all([ca, cb])
    ct_session.commit()
    return ca, cb


def _create(client, **body):
    return client.post('/uk/camera-traps/api/create-location', json=body)


def test_create_without_quality_keeps_old_behaviour(client_as, manager, parks, ct_session):
    from app.camera_traps.models import Location
    r = _create(client_as(manager), name='Т1', latitude='49.1', longitude='24.1',
                institution_id=parks[0].id)
    assert r.status_code == 201, r.get_json()
    loc = ct_session.get(Location, r.get_json()['location']['id'])
    assert (loc.coordinate_category, loc.coordinate_uncertainty_m) == ('exact', 20)


def test_create_with_manual_metres(client_as, manager, parks, ct_session):
    from app.camera_traps.models import Location
    r = _create(client_as(manager), name='Т2', latitude='49.2', longitude='24.2',
                institution_id=parks[0].id, coordinate_uncertainty_m=75)
    assert r.status_code == 201
    loc = ct_session.get(Location, r.get_json()['location']['id'])
    assert loc.coordinate_uncertainty_m == 75 and loc.coordinate_category == 'exact'


def test_create_rejects_bad_metres(client_as, manager, parks):
    r = _create(client_as(manager), name='Т3', latitude='49.3', longitude='24.3',
                institution_id=parks[0].id, coordinate_uncertainty_m='2.5')
    assert r.status_code == 400


def test_duplicate_measured_point_still_refused(client_as, manager, parks):
    cl = client_as(manager)
    assert _create(cl, name='Т4', latitude='49.4', longitude='24.4',
                   institution_id=parks[0].id).status_code == 201
    assert _create(cl, name='Т5', latitude='49.4', longitude='24.4',
                   institution_id=parks[0].id).status_code == 409


def test_centroid_takes_point_from_table_and_allows_several_cameras(
        client_as, manager, parks, centroids, ct_session):
    from app.camera_traps.models import Location
    cl = client_as(manager)
    ids = []
    for i in range(3):
        # Coordinates from the browser are ignored for a centroid.
        r = _create(cl, name=f'Камера {i}', latitude='1', longitude='1',
                    institution_id=parks[0].id, centroid_id=centroids[0].id)
        assert r.status_code == 201, r.get_json()
        ids.append(r.get_json()['location']['id'])
    for lid in ids:
        loc = ct_session.get(Location, lid)
        assert float(loc.latitude) == pytest.approx(48.16688)
        assert float(loc.longitude) == pytest.approx(24.35945)
        assert loc.coordinate_category == 'territory_centroid'
        assert loc.coordinate_uncertainty_m == 18600
    # A measured point may coincide with a centroid location.
    assert _create(cl, name='GPS', latitude='48.16688', longitude='24.35945',
                   institution_id=parks[0].id).status_code == 201


def test_centroid_of_another_institution_is_refused(client_as, manager, parks, centroids):
    r = _create(client_as(manager), name='Чужий', latitude='1', longitude='1',
                institution_id=parks[0].id, centroid_id=centroids[1].id)
    assert r.status_code == 400


def test_unknown_centroid_is_refused(client_as, manager, parks, centroids):
    r = _create(client_as(manager), name='Нема', latitude='1', longitude='1',
                institution_id=parks[0].id, centroid_id=999999)
    assert r.status_code == 400


def test_admin_create_and_update_keep_quality(client_as, make_user, parks, centroids, ct_session):
    from app.camera_traps.models import Location
    admin = make_user(username='cq_admin', roles=('admin',))
    cl = client_as(admin)
    r = cl.post('/uk/camera-traps/api/location/create', json={
        'name': 'Адмін', 'lat': 49.9, 'lon': 24.9, 'institution_ids': [parks[0].id],
        'centroid_id': centroids[0].id})
    assert r.status_code == 201, r.get_json()
    lid = r.get_json()['location_id']
    loc = ct_session.get(Location, lid)
    assert loc.coordinate_category == 'territory_centroid'
    assert float(loc.latitude) == pytest.approx(48.16688)

    # Old client: no quality keys, nothing changes.
    r = cl.post(f'/uk/camera-traps/api/update-location/{lid}', json={'name': 'Адмін 2'})
    assert r.status_code == 200
    ct_session.refresh(loc)
    assert loc.coordinate_category == 'territory_centroid' and loc.name == 'Адмін 2'

    # The camera point became known: measured, 10 m.
    r = cl.post(f'/uk/camera-traps/api/update-location/{lid}', json={
        'latitude': 48.2, 'longitude': 24.3, 'coordinate_uncertainty_m': 10})
    assert r.status_code == 200
    ct_session.refresh(loc)
    assert (loc.coordinate_category, loc.coordinate_uncertainty_m) == ('exact', 10)
    assert float(loc.latitude) == pytest.approx(48.2)

    detail = cl.get(f'/uk/camera-traps/api/location/{lid}').get_json()
    assert detail['coordinate_category'] == 'exact' and detail['coordinate_uncertainty_m'] == 10


def test_centroid_list_api(client_as, manager, parks, centroids):
    cl = client_as(manager)
    data = cl.get(f'/uk/camera-traps/api/territory-centroids?institution_id={parks[0].id}').get_json()
    assert [c['name'] for c in data['centroids']] == ['Парк А, масив 1']
    assert data['centroids'][0]['uncertainty_m'] == 18600
    assert cl.get('/uk/camera-traps/api/territory-centroids').get_json() == {'centroids': []}


def test_centroid_list_closed_to_verifiers(client_as, make_user):
    u = make_user(username='cq_verifier', roles=('ct_verifier',))
    r = client_as(u).get('/uk/camera-traps/api/territory-centroids?institution_id=1')
    assert r.status_code in (302, 403)


# manage-locations: tests/test_ct_manage_locations.py (needs its own session fake).
@pytest.mark.parametrize('path', ['/uk/camera-traps/upload-fast', '/uk/camera-traps/upload-video'])
def test_forms_carry_the_block(client_as, make_user, path):
    admin = make_user(username='cq_admin_pages', roles=('admin',))
    r = client_as(admin).get(path)
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'js/coord_quality.js' in html
    assert 'cq-preset' in html and 'value="centroid"' in html
    assert 'CoordQuality.attach' in html


# ─── Territory centroids from a boundary ──────────────────────────────────────

def _square(x, y, size):
    from shapely.geometry import box
    return box(x, y, x + size, y + size)


def test_split_parts_merges_close_and_separates_far():
    from shapely.geometry import MultiPolygon
    from scripts.build_territory_centroids import split_parts
    near = MultiPolygon([_square(0, 0, 1000), _square(2000, 0, 1000)])         # 1 km gap
    assert len(split_parts(near, merge_gap_m=5000)) == 1
    far = MultiPolygon([_square(0, 0, 3000), _square(50000, 0, 1000)])         # 47 km gap
    parts = split_parts(far, merge_gap_m=5000)
    assert len(parts) == 2 and parts[0].area > parts[1].area


def test_part_point_lies_on_the_part_and_radius_covers_it():
    from shapely.geometry import Polygon
    from scripts.build_territory_centroids import part_point
    sq = _square(0, 0, 10000)
    p, r = part_point(sq)
    assert sq.contains(p)
    assert r == 7100          # half-diagonal 7071 m, rounded up to 100 m
    # A U shape: the centroid falls in the gap, the point is moved onto the part.
    u = Polygon([(0, 0), (9000, 0), (9000, 9000), (6000, 9000), (6000, 3000),
                 (3000, 3000), (3000, 9000), (0, 9000)])
    p, r = part_point(u)
    assert u.buffer(1).contains(p)
    assert all(p.distance(type(p)(x, y)) <= r for x, y in u.exterior.coords)


def test_centroids_for_names_parts_and_skips_slivers():
    from shapely.geometry import MultiPolygon
    from shapely.ops import transform
    from scripts.build_territory_centroids import _to_wgs, centroids_for
    x0, y0 = 5300000, 3070000          # EPSG:3035, western Ukraine
    geom = MultiPolygon([_square(x0, y0, 10000), _square(x0 + 60000, y0, 4000),
                         _square(x0 + 120000, y0, 500)])                       # 0.25 km² sliver
    rows, skipped = centroids_for(transform(_to_wgs(), geom), 'Парк')
    assert len(rows) == 2 and skipped == [0.25]
    assert rows[0]['part_name'].startswith('Парк, масив 1')
    assert rows[0]['uncertainty_m'] >= 7100
    single, _ = centroids_for(transform(_to_wgs(), _square(x0, y0, 10000)), 'Парк')
    assert [r['part_name'] for r in single] == ['Парк']


# ─── Spatial readers ──────────────────────────────────────────────────────────

def test_gap_page_filter_reaches_every_query():
    from app.camera_traps import gap_analysis as ga
    session = MagicMock()
    session.execute.return_value.fetchall.return_value = []
    ga.fetch_gap_data(session, '1=1', {}, max_uncertainty_m=250)
    sql = str(session.execute.call_args_list[0].args[0])
    assert "coordinate_category = 'exact'" in sql and '<= 250' in sql


def test_report_totals_keep_centroids_maps_drop_them():
    from app.camera_traps import report_ct
    report = {'locations': [{'id': 1, 'lat': 49.0, 'lon': 24.0, 'precise': True},
                            {'id': 2, 'lat': 48.1, 'lon': 24.3, 'precise': False}]}
    assert [r['id'] for r in report_ct._mapped(report)] == [1]
    assert report_ct._coord_cell(report['locations'][1], 'lat') == '≈48.10000'
    assert report_ct._coord_cell(report['locations'][0], 'lat') == '49.00000'


def test_ct_stats_and_species_map_queries_filter():
    import inspect
    from app.camera_traps import routes
    src = inspect.getsource(routes)
    assert "coord_quality.precise_sql('locations')" in src     # dashboard map
    assert "coord_quality.precise_sql('l')" in src             # species map


def test_biotope_autoassign_skips_imprecise(monkeypatch):
    from app.camera_traps import biotope_autoassign as ba
    seen = []

    class Conn:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, stmt, *a, **k):
            seen.append(str(stmt))
            res = MagicMock()
            res.all.return_value = []
            return res

    engine = MagicMock()
    engine.connect.return_value = Conn()
    monkeypatch.setattr(ba, 'get_ct_engine', lambda: engine)
    monkeypatch.setattr(ba, 'get_biotope_mapping', lambda: {10: 1})
    for only_missing in (False, True):
        seen.clear()
        ba.assign_biotopes(radius_m=100, only_missing_locations=only_missing)
        joined = '\n'.join(seen)
        assert 'FROM locations' in joined
        assert "coordinate_category = 'exact'" in joined and '<= 100' in joined


def test_biotope_autoassign_source_uses_radius_limit():
    import inspect
    from app.camera_traps import biotope_autoassign as ba
    src = inspect.getsource(ba.assign_biotopes)
    assert "precise_sql('l', radius_m)" in src and "precise_sql('', radius_m)" in src


def test_sdm_reader_skips_centroids():
    from sqlalchemy import create_engine, text
    from app.sdm.adapters.ct_reader import read_camera_locations
    eng = create_engine('sqlite://')
    with eng.begin() as c:
        c.execute(text('CREATE TABLE locations (id INTEGER, latitude REAL, longitude REAL, '
                       'coordinate_category TEXT, coordinate_uncertainty_m INTEGER)'))
        c.execute(text("INSERT INTO locations VALUES (1, 49, 24, 'exact', 20), "
                       "(2, 48, 24, 'territory_centroid', 18600), (3, 48, 23, 'exact', 900)"))
    with eng.connect() as c:
        assert [l.id for l in read_camera_locations(c)] == [1]


def test_dwc_row_uses_location_uncertainty():
    """The DwC builder reads the columns, with the legacy value as fallback."""
    import inspect
    from app.camera_traps import data_export
    src = inspect.getsource(data_export.get_ct_occurrence_data)
    assert "row.get('coord_uncertainty_m') or LEGACY_UNCERTAINTY_M" in src
    assert src.count('l.coordinate_uncertainty_m AS coord_uncertainty_m') == 3
    from app.pam import utils as pam_utils
    psrc = inspect.getsource(pam_utils)
    assert "row.get('coordinate_uncertainty_m') or 20" in psrc
