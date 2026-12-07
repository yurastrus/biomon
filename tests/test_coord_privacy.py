# SPDX-License-Identifier: AGPL-3.0-only
"""Blurred location coordinates (coord_privacy.py in shared-ct and shared-pam).

Owner's request 2026-12-07: exact camera / recorder positions invite theft.
Only an admin and a manager of the location's institution see the exact
point; everybody else (anonymous, verifiers, managers of other institutions)
sees a stored point shifted exactly BLUR_DISTANCE_M metres. Public locations
are no exception.

* pure helpers (shown, fallback, CoordView) for both submodules;
* the ct_db / pam_db trigger on a throwaway PostgreSQL (pgserver, optional);
* the CT dashboard map API end to end on the SQLite test ct_db.
"""
import math
import shutil
import tempfile
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from flask import g

from app.camera_traps import coord_privacy as ct_cp
from app.pam import coord_privacy as pam_cp

MODULES = [ct_cp, pam_cp]


def _metres(lat1, lon1, lat2, lon2):
    """Equirectangular distance, plenty at 100 m."""
    dy = (lat2 - lat1) * 111320.0
    dx = (lon2 - lon1) * 111320.0 * math.cos(math.radians(lat1))
    return math.hypot(dx, dy)


# ─── pure helpers ────────────────────────────────────────────────────────────

@pytest.mark.parametrize('cp', MODULES)
def test_shown_exact_and_shifted(cp):
    assert cp.shown(True, Decimal('49.5'), Decimal('24.5'), 49.6, 24.6) == (49.5, 24.5)
    assert cp.shown(False, 49.5, 24.5, 49.6, 24.6) == (49.6, 24.6)


@pytest.mark.parametrize('cp', MODULES)
def test_missing_shifted_point_never_falls_back_to_exact(cp):
    lat, lon = cp.shown(False, 49.51234, 24.56789, None, None)
    assert (lat, lon) == (49.51, 24.57)
    assert cp.shown(False, None, None, None, None) == (None, None)


@pytest.mark.parametrize('cp', MODULES)
def test_distance_is_one_constant_and_validated(cp):
    assert cp.BLUR_DISTANCE_M == 100
    joined = ' '.join(cp.ddl_statements())
    assert '100.0 * cos(bearing)' in joined and "'blur distance 100 m'" in joined
    with pytest.raises(ValueError):
        cp.ddl_statements(0)


def _user(admin=False, manages=(), role='viewer'):
    roles = {role} | ({'admin'} if admin else set())
    return SimpleNamespace(
        is_authenticated=True,
        has_role=lambda *r: bool(roles & set(r)) or 'admin' in roles,
        manage_institution_ids=lambda module: list(manages))


ANON = SimpleNamespace(is_authenticated=False)


def _ct_session(links):
    session = MagicMock()
    session.execute.return_value = [(loc,) for loc in links]
    return session


@pytest.mark.parametrize('cp', MODULES)
def test_coord_view_who_gets_the_exact_point(cp):
    links = [10, 11]   # locations of the managed institution 1
    admin = cp.CoordView(_ct_session([]), _user(admin=True))
    assert admin.exact(10) and admin.exact(999)

    manager = cp.CoordView(_ct_session(links), _user(manages=[1], role='manager'))
    assert manager.exact(10) and not manager.exact(12)

    for nobody in (_user(role='ct_verifier'), _user(role='pam_verifier'), ANON):
        session = _ct_session(links)
        view = cp.CoordView(session, nobody)
        assert not view.exact(10)
        session.execute.assert_not_called()   # nothing managed -> no query


@pytest.mark.parametrize('cp', MODULES)
def test_coord_view_with_explicit_institutions(cp):
    """The PAM data download passes the export institutions instead."""
    view = cp.CoordView(_ct_session([5]), _user(role='analyst'), institution_ids=[3])
    assert view.exact(5) and not view.exact(6)
    assert view.point(6, 49.5, 24.5, 49.6, 24.6) == (49.6, 24.6)


# ─── the trigger on a real PostgreSQL ────────────────────────────────────────

CT_SCHEMA = """
CREATE TABLE locations (id SERIAL PRIMARY KEY, name TEXT,
    latitude NUMERIC(10, 5) NOT NULL, longitude NUMERIC(10, 5) NOT NULL);
"""
PAM_SCHEMA = """
CREATE TABLE locations (location_id SERIAL PRIMARY KEY, location_name TEXT,
    lat REAL, lon REAL);
"""


@pytest.fixture(scope='module')
def pg():
    pgserver = pytest.importorskip('pgserver')
    from sqlalchemy import create_engine
    root = tempfile.mkdtemp(prefix='coordblur_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    eng = create_engine(srv.get_uri())
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


def _install(pg, cp, schema, distance=None):
    from sqlalchemy import text
    with pg.begin() as c:
        c.exec_driver_sql('DROP TABLE IF EXISTS locations CASCADE')
        c.exec_driver_sql(schema)
        for stmt in (cp.ddl_statements() if distance is None else cp.ddl_statements(distance)):
            c.execute(text(stmt))


def _cols(cp):
    key = 'id' if cp is ct_cp else 'location_id'
    name = 'name' if cp is ct_cp else 'location_name'
    return key, name


def _row(pg, cp, loc_id):
    from sqlalchemy import text
    key, _ = _cols(cp)
    with pg.connect() as c:
        return c.execute(text(
            f'SELECT {cp.LAT}::float, {cp.LON}::float, {cp.LAT_PUB}::float, {cp.LON_PUB}::float '
            f'FROM locations WHERE {key} = :i'), {'i': loc_id}).fetchone()


@pytest.mark.integration
@pytest.mark.parametrize('cp,schema', [(ct_cp, CT_SCHEMA), (pam_cp, PAM_SCHEMA)])
def test_trigger_shifts_once_and_redraws_only_when_the_point_moves(pg, cp, schema):
    from sqlalchemy import text
    _install(pg, cp, schema)
    key, name = _cols(cp)
    with pg.begin() as c:
        loc_id = c.execute(text(
            f'INSERT INTO locations ({name}, {cp.LAT}, {cp.LON}) VALUES (:n, 49.5, 24.5) '
            f'RETURNING {key}'), {'n': 'A'}).scalar()
    lat, lon, plat, plon = _row(pg, cp, loc_id)
    # 1e-5 degree storage (CT NUMERIC) or float32 (PAM REAL): a few metres off.
    assert _metres(lat, lon, plat, plon) == pytest.approx(100, abs=3)

    # An unrelated update keeps the point; so does a hand edit of the public one.
    with pg.begin() as c:
        c.execute(text(f"UPDATE locations SET {name} = 'B' WHERE {key} = :i"), {'i': loc_id})
        c.execute(text(f'UPDATE locations SET {cp.LAT_PUB} = 0, {cp.LON_PUB} = 0 '
                       f'WHERE {key} = :i'), {'i': loc_id})
    assert _row(pg, cp, loc_id)[2:] == (plat, plon)

    # Moving the device draws a new point around the new position.
    with pg.begin() as c:
        c.execute(text(f'UPDATE locations SET {cp.LAT} = 49.6 WHERE {key} = :i'), {'i': loc_id})
    lat2, lon2, plat2, plon2 = _row(pg, cp, loc_id)
    assert _metres(lat2, lon2, plat2, plon2) == pytest.approx(100, abs=3)
    assert (plat2, plon2) != (plat, plon)


@pytest.mark.integration
@pytest.mark.parametrize('cp,schema', [(ct_cp, CT_SCHEMA), (pam_cp, PAM_SCHEMA)])
def test_recompute_with_a_new_distance(pg, cp, schema):
    """What init_coord_blur --apply --recompute does after BLUR_DISTANCE_M changes."""
    from sqlalchemy import text
    _install(pg, cp, schema)
    _, name = _cols(cp)
    with pg.begin() as c:
        for i in range(20):
            c.execute(text(f'INSERT INTO locations ({name}, {cp.LAT}, {cp.LON}) '
                           f'VALUES (:n, :lat, 24.5)'), {'n': f'L{i}', 'lat': 48 + i / 10})
    _install_function_only(pg, cp, 250)
    with pg.begin() as c:
        c.execute(text(f'UPDATE locations SET {cp.LAT_PUB} = NULL, {cp.LON_PUB} = NULL'))
        rows = c.execute(text(f'SELECT {cp.LAT}::float, {cp.LON}::float, {cp.LAT_PUB}::float, '
                              f'{cp.LON_PUB}::float FROM locations')).fetchall()
    dists = [_metres(*r) for r in rows]
    assert all(d == pytest.approx(250, abs=3) for d in dists)
    # Directions really are random, not one shared offset.
    assert len({(round(r[2] - r[0], 5), round(r[3] - r[1], 5)) for r in rows}) > 10


def _install_function_only(pg, cp, distance):
    from sqlalchemy import text
    with pg.begin() as c:
        for stmt in cp.ddl_statements(distance):
            c.execute(text(stmt))


# ─── CT dashboard map API, end to end ────────────────────────────────────────

URL = '/uk/camera-traps/api/stats/locations?start_date=2025-01-01&end_date=2025-12-31'
EXACT = (49.12345, 24.54321)
SHIFTED = (49.12435, 24.54321)


@pytest.fixture
def public_camera(ct_session, db_session, make_ct_location, make_ct_observation, make_ct_photo):
    """A PUBLIC location of institution 'Reserve' with one photo."""
    from datetime import datetime
    from app.camera_traps.models import location_institutions
    from app.models import Institution
    inst = Institution(name_uk='Заповідник', code='RSV')
    db_session.add(inst)
    db_session.commit()
    loc = make_ct_location(latitude=EXACT[0], longitude=EXACT[1], visibility_level=0,
                           latitude_public=Decimal(str(SHIFTED[0])),
                           longitude_public=Decimal(str(SHIFTED[1])))
    ct_session.execute(location_institutions.insert().values(
        location_id=loc.id, institution_id=inst.id))
    ct_session.commit()
    obs = make_ct_observation(location=loc, series_start_time=datetime(2025, 6, 1, 12))
    make_ct_photo(observation=obs, captured_at=datetime(2025, 6, 1, 12))
    # The visibility filter uses PostgreSQL's ANY(), which SQLite lacks; it is
    # not what is tested here (the location is public anyway).
    with patch('app.camera_traps.routes.get_ct_session', return_value=ct_session), \
         patch('app.camera_traps.routes.close_ct_session'), \
         patch('app.camera_traps.routes.get_institution_filter', return_value=('1=1', {})):
        yield loc, inst


def _point(client):
    g.pop('_login_user', None)   # one app context for every client (CLAUDE.md)
    resp = client.get(URL)
    assert resp.status_code == 200
    (marker,) = resp.get_json()
    return marker['lat'], marker['lon']


def test_anonymous_sees_the_shifted_point(app, client, public_camera):
    assert _point(client) == SHIFTED


def test_admin_sees_the_exact_point(auth_client, public_camera):
    assert _point(auth_client(role='admin')) == EXACT


def test_verifier_of_the_institution_sees_the_shifted_point(
        app, db_session, make_user, public_camera):
    from app.models import UserInstitution
    _, inst = public_camera
    u = make_user(username='verif', roles=('ct_verifier',))
    u.institution_links.append(UserInstitution(institution_id=inst.id, can_view_ct=True))
    db_session.commit()
    cl = app.test_client()
    with cl.session_transaction() as sess:
        sess['_user_id'] = str(u.id)
    assert _point(cl) == SHIFTED


def test_manager_of_the_institution_sees_the_exact_point(
        app, db_session, make_user, public_camera):
    from app.models import UserInstitution
    _, inst = public_camera
    u = make_user(username='boss', roles=('manager',))
    u.institution_links.append(UserInstitution(
        institution_id=inst.id, can_view_ct=True, can_manage_ct=True))
    db_session.commit()
    cl = app.test_client()
    with cl.session_transaction() as sess:
        sess['_user_id'] = str(u.id)
    assert _point(cl) == EXACT


def test_manager_of_another_institution_sees_the_shifted_point(auth_client, public_camera):
    assert _point(auth_client(role='manager', manages=True)) == SHIFTED
