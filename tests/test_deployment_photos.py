# SPDX-License-Identifier: AGPL-3.0-only
"""Deployment photos on service visits (CT and PAM, 2026-12).

Pure parts (image processing, paths, storage root) run everywhere. The
database functions and the routes run on a throwaway PostgreSQL through the
optional dev package ``pgserver`` (skipped without it), with each module's own
DDL, so the SQL that runs on prod is the SQL tested here.
"""
import io
import os
import shutil
import tempfile
from datetime import datetime
from unittest.mock import patch

import pytest
from PIL import Image

from app.camera_traps import deployment_photos as ct_photos
from app.pam import deployment_photos as pam_photos

MODULES = [ct_photos, pam_photos]


def jpeg_bytes(w=3000, h=2000, orientation=None, gps=False, color=(30, 120, 60)):
    img = Image.new('RGB', (w, h), color)
    # Mark the top-left corner so a rotation is visible.
    img.paste((250, 0, 0), (0, 0, w // 4, h // 4))
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    if gps:
        exif[0x8825] = {1: 'N', 2: (49.0, 50.0, 0.0), 3: 'E', 4: (24.0, 1.0, 0.0)}
    buf = io.BytesIO()
    img.save(buf, 'JPEG', exif=exif.tobytes())
    return buf.getvalue()


# ── pure ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('mod', MODULES)
def test_process_image_downscales_and_drops_exif(mod):
    full, thumb, w, h = mod.process_image(jpeg_bytes(gps=True))
    assert (w, h) == (mod.MAX_SIDE, round(2000 * mod.MAX_SIDE / 3000))
    with Image.open(io.BytesIO(full)) as im:
        assert im.size == (w, h)
        assert not im.getexif()            # no GPS, no camera data
    with Image.open(io.BytesIO(thumb)) as im:
        assert max(im.size) == mod.THUMB_SIDE
        assert not im.getexif()


@pytest.mark.parametrize('mod', MODULES)
def test_process_image_applies_orientation(mod):
    # Orientation 6 = rotate 90° clockwise to display: landscape becomes portrait.
    _full, _thumb, w, h = mod.process_image(jpeg_bytes(400, 200, orientation=6))
    assert (w, h) == (200, 400)


@pytest.mark.parametrize('mod', MODULES)
def test_process_image_flattens_png_transparency(mod):
    img = Image.new('RGBA', (50, 40), (0, 0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    full, _thumb, w, h = mod.process_image(buf.getvalue())
    with Image.open(io.BytesIO(full)) as im:
        assert im.format == 'JPEG' and (w, h) == (50, 40)
        assert im.getpixel((10, 10))[0] > 240     # white, not black


@pytest.mark.parametrize('mod', MODULES)
def test_process_image_rejects_non_images(mod):
    with pytest.raises(mod.PhotoError):
        mod.process_image(b'not an image at all')


@pytest.mark.parametrize('mod', MODULES)
def test_file_path_rejects_unsafe_keys(mod):
    with pytest.raises(ValueError):
        mod.file_path('/r', 1, 2, '../etc', 'full')
    p = mod.file_path('/r', 1, 2, 'abc123', 'thumb')
    assert p == os.path.join('/r', mod.MODULE_FOLDER, '1', '2', 'abc123_thumb.jpg')


def test_photos_root_config_and_fallbacks(app):
    vol = os.path.join(os.sep, 'mnt', 'vol')
    with app.app_context():
        cfg = app.config
        saved = (cfg.get('DEPLOYMENT_PHOTOS_PATH'), dict(cfg.get('CAMERA_TRAP_CONFIG') or {}),
                 cfg.get('PAM_UPLOAD_PATH'))
        try:
            cfg['DEPLOYMENT_PHOTOS_PATH'] = None
            cfg['CAMERA_TRAP_CONFIG'] = {**saved[1], 'UPLOAD_PATH': os.path.join(vol, 'camera_trap_data')}
            cfg['PAM_UPLOAD_PATH'] = os.path.join(vol, 'pam_data_import', 'segments')
            # Both modules land on the same root next to their data folders.
            assert ct_photos.photos_root() == os.path.join(vol, 'deployment_photos')
            assert pam_photos.photos_root() == os.path.join(vol, 'deployment_photos')
            cfg['DEPLOYMENT_PHOTOS_PATH'] = '/explicit'
            assert ct_photos.photos_root() == pam_photos.photos_root() == '/explicit'
        finally:
            cfg['DEPLOYMENT_PHOTOS_PATH'], cfg['CAMERA_TRAP_CONFIG'], cfg['PAM_UPLOAD_PATH'] = saved


def test_js_copies_and_limits_match():
    """The two helper copies may diverge, but the server limit and the
    browser's resize must agree with the module constants."""
    root = os.path.join(os.path.dirname(__file__), '..', 'app')
    for mod, sub in ((ct_photos, 'camera_traps'), (pam_photos, 'pam')):
        js = open(os.path.join(root, sub, 'static', 'js', 'visit_photos.js'), encoding='utf-8').read()
        assert f'const MAX_SIDE = {mod.MAX_SIDE};' in js
    assert ct_photos.MAX_PHOTOS_PER_VISIT == pam_photos.MAX_PHOTOS_PER_VISIT == 10


def test_table_exists_is_false_on_mocks():
    """A MagicMock connection (most route tests) must not switch photos on."""
    from unittest.mock import MagicMock
    for mod in MODULES:
        mod.reset_table_cache()
        assert mod.table_exists(MagicMock()) is False
        mod.reset_table_cache()


# ── PostgreSQL ───────────────────────────────────────────────────────────

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

BASE_SCHEMA = """
CREATE TABLE service_visits (
    id SERIAL PRIMARY KEY, location_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    visit_datetime TIMESTAMP NOT NULL, visit_purpose_id INTEGER NOT NULL DEFAULT 1,
    battery_type_id INTEGER, is_camera_operational BOOLEAN,
    sd_card_changed BOOLEAN NOT NULL DEFAULT FALSE, photos_on_card INTEGER,
    comments TEXT, created_at TIMESTAMP DEFAULT now());
CREATE TABLE location_institutions (location_id INTEGER, institution_id INTEGER);
"""


@pytest.fixture(scope='module')
def pg():
    pgserver = pytest.importorskip('pgserver')
    root = tempfile.mkdtemp(prefix='vphotos_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engines = {}
    for mod in MODULES:
        name = 'db_' + mod.MODULE_FOLDER
        admin = create_engine(srv.get_uri(), isolation_level='AUTOCOMMIT')
        with admin.connect() as c:
            c.exec_driver_sql(f'DROP DATABASE IF EXISTS {name}')
            c.exec_driver_sql(f'CREATE DATABASE {name}')
        admin.dispose()
        eng = create_engine(srv.get_uri(database=name))
        with eng.begin() as c:
            c.exec_driver_sql(BASE_SCHEMA)
            c.exec_driver_sql(mod.DDL)
        engines[mod] = eng
    yield engines
    for eng in engines.values():
        eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def files_root():
    d = tempfile.mkdtemp(prefix='vphotos_files_')
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _fresh(engine):
    with engine.begin() as c:
        c.execute(text('TRUNCATE service_visits, service_visit_photos RESTART IDENTITY CASCADE'))
        c.execute(text("""INSERT INTO service_visits (location_id, user_id, visit_datetime) VALUES
            (7, 1, '2026-05-01 10:00'), (7, 2, '2026-06-01 10:00'), (8, 1, '2026-06-02 10:00')"""))


@pytest.mark.integration
@pytest.mark.parametrize('mod', MODULES)
def test_add_list_delete_cycle(pg, files_root, app, mod):
    eng = pg[mod]
    _fresh(eng)
    with app.app_context(), eng.connect() as conn:
        mod.reset_table_cache()
        assert mod.table_exists(conn)
        a = mod.add_photo(conn, visit_id=1, location_id=7, user_id=1, data=jpeg_bytes(800, 600),
                          original_name='IMG_1.jpg', root=files_root)
        b = mod.add_photo(conn, visit_id=2, location_id=7, user_id=2, data=jpeg_bytes(800, 600),
                          original_name='IMG_2.jpg', root=files_root)
        c = mod.add_photo(conn, visit_id=3, location_id=8, user_id=1, data=jpeg_bytes(800, 600),
                          original_name=None, root=files_root)
        conn.commit()
        for p in (a, b, c):
            for size in ('full', 'thumb'):
                assert os.path.isfile(mod.file_path(files_root, p['location_id'], p['visit_id'],
                                                    p['file_key'], size))

        by_visit = mod.photos_by_visit(conn, [1, 2])
        assert [r.id for r in by_visit[1]] == [a['id']]
        latest = mod.latest_by_location(conn, [7, 8])
        # Newest visit first.
        assert [r.id for r in latest[7]] == [b['id'], a['id']]
        assert [r.id for r in latest[8]] == [c['id']]
        assert mod.latest_by_location(conn, [7], per_location=1)[7][0].id == b['id']

        js = mod.photo_json(latest[7][0], 'uk', latest[7][0].visit_datetime)
        assert js['thumb'].endswith(f"/service-visit-photo/{b['id']}/thumb")
        assert js['date'] == '01.06.2026'

        # Deleting the visit takes its photo rows with it.
        conn.execute(text('DELETE FROM service_visits WHERE id = 2'))
        conn.commit()
        assert mod.get_photo(conn, b['id']) is None
        mod.remove_files(files_root, 7, 2)
        assert not os.path.exists(mod.visit_folder(files_root, 7, 2))
        assert os.path.isdir(mod.visit_folder(files_root, 7, 1))


@pytest.mark.integration
@pytest.mark.parametrize('mod', MODULES)
def test_limit_per_visit_and_bad_upload(pg, files_root, app, mod):
    eng = pg[mod]
    _fresh(eng)
    small = jpeg_bytes(100, 80)
    with app.test_request_context(), eng.connect() as conn:
        for _i in range(mod.MAX_PHOTOS_PER_VISIT):
            mod.add_photo(conn, visit_id=1, location_id=7, user_id=1, data=small,
                          original_name='x.jpg', root=files_root)
        with pytest.raises(mod.PhotoError):
            mod.add_photo(conn, visit_id=1, location_id=7, user_id=1, data=small,
                          original_name='x.jpg', root=files_root)
        with pytest.raises(mod.PhotoError):
            mod.add_photo(conn, visit_id=2, location_id=7, user_id=1, data=b'junk',
                          original_name='x.txt', root=files_root)
        conn.rollback()
    # Nothing of visit 2 was written.
    assert not os.path.exists(mod.visit_folder(files_root, 7, 2))


# ── routes ───────────────────────────────────────────────────────────────

@pytest.fixture
def photo_cfg(app, files_root):
    old = app.config.get('DEPLOYMENT_PHOTOS_PATH')
    app.config['DEPLOYMENT_PHOTOS_PATH'] = files_root
    for mod in MODULES:
        mod.reset_table_cache()
    yield files_root
    app.config['DEPLOYMENT_PHOTOS_PATH'] = old
    for mod in MODULES:
        mod.reset_table_cache()


def _upload(client, url, data=None):
    return client.post(url, data={'photo': (io.BytesIO(data or jpeg_bytes(640, 480)), 'IMG.jpg')},
                       content_type='multipart/form-data')


@pytest.mark.integration
def test_pam_routes(pg, photo_cfg, auth_client):
    eng = pg[pam_photos]
    _fresh(eng)
    client = auth_client(role='manager', manages=True)
    with patch('app.pam.routes.get_pam_db_connection', side_effect=eng.connect), \
         patch('app.pam.routes._user_can_edit_pam_location', return_value=True), \
         patch('app.pam.routes._check_visit_editable', return_value=None):
        r = _upload(client, '/uk/api/pam/service-visit/1/photos')
        assert r.status_code == 201, r.get_json()
        photo = r.get_json()['photo']
        assert photo['thumb'] == f"/uk/pam/service-visit-photo/{photo['id']}/thumb"
        r = client.get(photo['thumb'])
        assert r.status_code == 200 and r.mimetype == 'image/jpeg'
        assert 'private' in r.headers['Cache-Control']
        assert client.get(photo['full']).status_code == 200

        bad = _upload(client, '/uk/api/pam/service-visit/1/photos', b'nope')
        assert bad.status_code == 400

        r = client.post(f"/uk/api/pam/service-visit-photo/{photo['id']}/delete")
        assert r.status_code == 200
        assert client.get(photo['thumb']).status_code == 404

    # A person who does not manage the location sees nothing.
    with patch('app.pam.routes.get_pam_db_connection', side_effect=eng.connect), \
         patch('app.pam.routes._user_can_edit_pam_location', return_value=True), \
         patch('app.pam.routes._check_visit_editable', return_value=None):
        photo = _upload(client, '/uk/api/pam/service-visit/1/photos').get_json()['photo']
    with patch('app.pam.routes.get_pam_db_connection', side_effect=eng.connect), \
         patch('app.pam.routes._user_can_edit_pam_location', return_value=False):
        assert client.get(photo['thumb']).status_code == 404


@pytest.mark.integration
def test_pam_upload_needs_edit_right(pg, photo_cfg, auth_client):
    eng = pg[pam_photos]
    _fresh(eng)
    client = auth_client(role='manager', manages=True)
    from flask import jsonify
    with patch('app.pam.routes.get_pam_db_connection', side_effect=eng.connect), \
         patch('app.pam.routes._check_visit_editable',
               side_effect=lambda *a: (jsonify({'error': 'no'}), 403)):
        assert _upload(client, '/uk/api/pam/service-visit/1/photos').status_code == 403
    with eng.connect() as c:
        assert c.execute(text('SELECT COUNT(*) FROM service_visit_photos')).scalar() == 0


@pytest.mark.integration
def test_routes_answer_503_without_table(photo_cfg, auth_client):
    client = auth_client(role='manager', manages=True)
    with patch.object(pam_photos, 'table_exists', return_value=False), \
         patch('app.pam.routes.get_pam_db_connection'):
        assert _upload(client, '/uk/api/pam/service-visit/1/photos').status_code == 503
    with patch.object(ct_photos, 'table_exists', return_value=False), \
         patch('app.camera_traps.routes.get_ct_session'), \
         patch('app.camera_traps.routes.close_ct_session'):
        assert _upload(client, '/uk/camera-traps/api/service-visit/1/photos').status_code == 503


@pytest.mark.integration
def test_ct_routes(pg, photo_cfg, auth_client):
    eng = pg[ct_photos]
    _fresh(eng)
    Session = sessionmaker(bind=eng)
    sessions = []

    def get_session():
        s = Session()
        sessions.append(s)
        return s

    def close_session():
        while sessions:
            sessions.pop().close()

    client = auth_client(role='manager', manages=True)
    from app.models import User
    with patch('app.camera_traps.routes.get_ct_session', side_effect=get_session), \
         patch('app.camera_traps.routes.close_ct_session', side_effect=close_session), \
         patch('app.camera_traps.routes._user_can_manage_location', return_value=True):
        user = User.query.filter_by(username='test_manager').one()
        inst_id = user.institution_links[0].institution_id
        with eng.begin() as c:
            c.execute(text('UPDATE service_visits SET user_id = :u WHERE id = 1'), {'u': user.id})
            c.execute(text('DELETE FROM location_institutions'))
            c.execute(text('INSERT INTO location_institutions VALUES (7, :i)'), {'i': inst_id})
        r = _upload(client, '/uk/camera-traps/api/service-visit/1/photos')
        assert r.status_code == 201, r.get_json()
        photo = r.get_json()['photo']
        assert photo['full'] == f"/uk/camera-traps/service-visit-photo/{photo['id']}/full"
        assert client.get(photo['thumb']).status_code == 200

        # Visit 2 belongs to someone else: no adding photos to it.
        assert _upload(client, '/uk/camera-traps/api/service-visit/2/photos').status_code == 403

        # Deleting the visit removes the photo rows and the files.
        r = client.post('/uk/camera-traps/api/service-visit/1/delete')
        assert r.status_code == 200, r.get_json()
        assert not os.path.exists(ct_photos.visit_folder(photo_cfg, 7, 1))
        assert client.get(photo['thumb']).status_code == 404

    with patch('app.camera_traps.routes.get_ct_session', side_effect=get_session), \
         patch('app.camera_traps.routes.close_ct_session', side_effect=close_session), \
         patch('app.camera_traps.routes._user_can_manage_location', return_value=False):
        assert _upload(client, '/uk/camera-traps/api/service-visit/3/photos').status_code == 403


@pytest.mark.integration
def test_ct_service_plan_rows_carry_photos(pg, photo_cfg, app):
    """load_service_plan attaches the newest photos of each location."""
    eng = pg[ct_photos]
    _fresh(eng)
    with app.test_request_context(), eng.connect() as conn:
        mod = ct_photos
        mod.add_photo(conn, visit_id=1, location_id=7, user_id=1, data=jpeg_bytes(300, 200),
                      original_name='a.jpg', root=photo_cfg)
        conn.commit()
        latest = mod.latest_by_location(conn, [7])
        row = mod.photo_json(latest[7][0], 'en', latest[7][0].visit_datetime)
        assert row['date'] == datetime(2026, 5, 1).strftime('%d.%m.%Y')
        assert row['thumb'].startswith('/en/camera-traps/service-visit-photo/')
