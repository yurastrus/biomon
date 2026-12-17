# SPDX-License-Identifier: AGPL-3.0-only
"""
Exercise every query changed for coordinate quality (coord_quality.py) on a
SCHEMA-ONLY copy of the real ct_db and pam_db, in a throwaway PostgreSQL.

The real databases are only read (pg_dump -s, no rows). The copy gets
scripts/init_coord_blur and scripts/init_coord_quality applied, a measured
location and a territory-centroid location with one verified series each, and
then the changed endpoints and readers run as admin, manager and verifier.
Any 500 or SQL error is printed; a few results are asserted (the centroid is on
no map, the export carries its uncertainty).

Needs the dev package pgserver.
    venv/Scripts/python -m scripts.check_coord_quality_schema
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from scripts.check_coord_blur_schema import dump_schemas, load  # noqa: E402

SEED_CT = """
DROP TRIGGER IF EXISTS trg_update_location_geom ON locations;
INSERT INTO species (id, scientific_name, common_name_ua, common_name_en, category)
VALUES (1, 'Capreolus capreolus', 'Козуля', 'Roe deer', 'mammal');
INSERT INTO locations (id, name, latitude, longitude, photo_count, created_at, visibility_level, is_valid)
VALUES (1, 'GPS camera', 49.12345, 24.54321, 0, now(), 0, true);
INSERT INTO location_institutions (location_id, institution_id) VALUES (1, 1);
"""
SEED_CT_AFTER = """
INSERT INTO territory_centroids (id, institution_id, part_name, latitude, longitude, uncertainty_m, area_km2)
VALUES (1, 1, 'Заповідник', 48.5, 24.0, 15000, 300);
INSERT INTO locations (id, name, latitude, longitude, photo_count, created_at, visibility_level, is_valid,
                       coordinate_uncertainty_m, coordinate_category)
VALUES (2, 'Centroid camera', 48.5, 24.0, 0, now(), 0, true, 15000, 'territory_centroid');
INSERT INTO location_institutions (location_id, institution_id) VALUES (2, 1);
INSERT INTO observations (id, location_id, series_start_time, series_end_time, status, photo_count,
                          uploaded_by_id, flagged)
VALUES (1, 1, '2026-05-01 10:00', '2026-05-01 10:01', 'completed', 1, 1, false),
       (2, 2, '2026-05-02 10:00', '2026-05-02 10:01', 'completed', 1, 1, false);
INSERT INTO photos (id, observation_id, original_filename, system_filename, captured_at, status, is_favorite)
VALUES (1, 1, 'a.jpg', 'a.jpg', '2026-05-01 10:00', 'completed', false),
       (2, 2, 'b.jpg', 'b.jpg', '2026-05-02 10:00', 'completed', false);
INSERT INTO identifications (id, photo_id, user_id, species_id, quantity, created_at)
VALUES (1, 1, 1, 1, 1, now()), (2, 1, 2, 1, 1, now()), (3, 2, 1, 1, 1, now()), (4, 2, 2, 1, 1, now());
SELECT setval(pg_get_serial_sequence('locations', 'id'), 100);
"""
SEED_PAM = """
INSERT INTO locations (location_id, location_name, lat, lon, visibility_level)
VALUES (1, 'Recorder', 49.12345, 24.54321, 0);
INSERT INTO location_institutions (location_id, institution_id) VALUES (1, 1);
INSERT INTO species (species_id, scientific_name, common_name_uk, common_name_en)
VALUES (1, 'Strix aluco', 'Сова сіра', 'Tawny owl');
"""


def _exec_all(uri, sql):
    from sqlalchemy import create_engine, text
    errors = []
    with create_engine(uri).connect() as c:
        for stmt in filter(str.strip, sql.split(';')):
            try:
                with c.begin():
                    c.execute(text(stmt))
            except Exception as exc:   # columns the copy may differ in: report, go on
                errors.append(f'{stmt.strip().splitlines()[0][:70]}: {str(exc).splitlines()[0][:160]}')
    for e in errors:
        print('  seed skipped:', e)


def main():
    import pgserver
    from sqlalchemy import create_engine, text
    tmp = tempfile.mkdtemp(prefix='coordquality_check_')
    srv = None
    try:
        print('dumping schemas (read only)...')
        schemas, bin_dir = dump_schemas(tmp)
        srv = pgserver.get_server(os.path.join(tmp, 'pg'), cleanup_mode='stop')
        base = create_engine(srv.get_uri(), isolation_level='AUTOCOMMIT')
        with base.connect() as c:
            c.execute(text('CREATE DATABASE ct_check'))
            c.execute(text('CREATE DATABASE pam_check'))
        uri = srv.get_uri()
        ct_uri = uri.rsplit('/', 1)[0] + '/ct_check'
        pam_uri = uri.rsplit('/', 1)[0] + '/pam_check'
        for name, key, u, seed in (('ct', 'CT_DATABASE_URL', ct_uri, SEED_CT),
                                   ('pam', 'PAM_DATABASE_URL', pam_uri, SEED_PAM)):
            print(f'[{name}]')
            load(u.split('?')[0], schemas[key], bin_dir)
            _exec_all(u, seed)

        os.environ.update({'CT_DATABASE_URL': ct_uri, 'PAM_DATABASE_URL': pam_uri,
                           'DATABASE_URL': 'sqlite:///:memory:',
                           'GEODATA_DATABASE_URI': pam_uri, 'SDM_DATABASE_URL': pam_uri})
        from scripts import init_coord_blur, init_coord_quality
        for name in ('ct', 'pam'):
            init_coord_blur.run(name, apply=True, recompute=False)
            init_coord_quality.run(name, apply=True)
            init_coord_quality.run(name, apply=True)     # idempotent
        _exec_all(ct_uri, SEED_CT_AFTER)

        ok = check(ct_uri, pam_uri)
        print('\nALL OK' if ok else '\nFAILURES above')
        return ok
    finally:
        if srv is not None:
            try:
                srv.cleanup()
            except Exception:
                pass
        shutil.rmtree(tmp, ignore_errors=True)


def check(ct_uri, pam_uri):
    from flask import g
    from sqlalchemy import create_engine
    from app import create_app
    from app.extensions import db
    from app.models import Institution, Role, User, UserInstitution
    app = create_app('testing')
    assert app.config['CT_DATABASE_URI'] == ct_uri and app.config['PAM_DATABASE_URI'] == pam_uri
    failures = []

    def expect(cond, label):
        print(f'{"ok  " if cond else "FAIL"} {label}')
        if not cond:
            failures.append(label)

    with app.app_context():
        db.create_all()
        db.session.add(Institution(id=1, name_uk='Заповідник', code='RSV'))
        users = {}
        for login, role, manages in (('admin', 'admin', False), ('boss', 'manager', True),
                                     ('verif', 'ct_verifier', False)):
            r = Role.query.filter_by(name=role).first() or Role(name=role)
            u = User(username=login, email=f'{login}@example.test', password_hash='x')
            u.roles.append(r)
            u.institution_links.append(UserInstitution(
                institution_id=1, can_view_ct=True, can_view_pam=True,
                can_manage_ct=manages, can_manage_pam=manages,
                can_export_ct=True, can_export_pam=True))
            db.session.add(u)
            users[login] = u
        db.session.commit()

        win = 'start_date=2026-01-01&end_date=2026-12-31'

        def client(who):
            cl = app.test_client()
            with cl.session_transaction() as sess:
                sess['_user_id'] = str(users[who].id)
                sess['_fresh'] = True
            return cl

        def call(who, method, url, **kw):
            g.pop('_login_user', None)
            resp = getattr(client(who), method)(url, **kw)
            expect(resp.status_code < 500, f'{resp.status_code} {who:6} {method.upper()} {url.split("?")[0]}')
            return resp

        r = call('admin', 'get', '/uk/camera-traps/api/stats/locations?' + win)
        ids = sorted(x['id'] for x in (r.get_json() or []))
        expect(ids == [1], f'dashboard map keeps only the GPS camera: {ids}')
        r = call('admin', 'get', '/uk/camera-traps/api/stats/distribution-map?species_id=1&' + win)
        locs = sorted(x['id'] for x in ((r.get_json() or {}).get('locations') or []))
        expect(locs == [1], f'species map keeps only the GPS camera: {locs}')
        r = call('admin', 'get', '/uk/camera-traps/api/gap-analysis/grid?' + win)
        r = call('admin', 'get', '/uk/camera-traps/api/location/2')
        expect((r.get_json() or {}).get('coordinate_category') == 'territory_centroid',
               'location detail carries the category')
        r = call('boss', 'get', '/uk/camera-traps/api/territory-centroids?institution_id=1')
        expect(len((r.get_json() or {}).get('centroids', [])) == 1, 'centroid list')
        for i in range(2):
            r = call('boss', 'post', '/uk/camera-traps/api/create-location', json={
                'name': f'Cam {i}', 'latitude': '1', 'longitude': '1',
                'institution_id': 1, 'centroid_id': 1})
            expect(r.status_code == 201, f'centroid location {i} created: {r.get_json()}')
        r = call('boss', 'post', '/uk/camera-traps/api/create-location', json={
            'name': 'GPS 2', 'latitude': '49.3', 'longitude': '24.3', 'institution_id': 1,
            'coordinate_uncertainty_m': 15})
        expect(r.status_code == 201, 'measured location created')
        new_id = (r.get_json() or {}).get('location', {}).get('id')
        r = call('boss', 'post', f'/uk/camera-traps/api/update-location/{new_id}', json={
            'name': 'GPS 2b', 'centroid_id': 1, 'institution_ids': [1]})
        expect(r.status_code == 200, 'update to centroid')

        r = call('admin', 'get', '/uk/camera-traps/api/data-download?export_mode=consensus'
                                 '&filter_type=all&institution_ids=1&' + win)
        body = r.get_data(as_text=True)
        expect('15000' in body and 'Territory centroid' in body, 'DwC carries the centroid uncertainty')
        r = call('admin', 'get', '/uk/camera-traps/api/data-download-camtrap-dp?export_mode=consensus'
                                 '&filter_type=all&institution_ids=1&' + win)

        r = call('admin', 'get', '/uk/api/pam/gap-analysis/grid?' + win)
        r = call('admin', 'get', '/uk/api/pam/export-detailed-data?species=Strix+aluco&' + win)

        from app.sdm.adapters.ct_reader import read_camera_locations
        with create_engine(ct_uri).connect() as c:
            sdm_ids = [l.id for l in read_camera_locations(c)]
        expect(2 not in sdm_ids and 1 in sdm_ids, f'SDM reader skips centroids: {sdm_ids}')

        from unittest.mock import patch
        from app.camera_traps import biotope_autoassign as ba
        seen = {}

        def fake_hist(points, radius_m):
            seen['ids'] = sorted(p[0] for p in points)
            return {}
        with patch.object(ba, 'get_biotope_mapping', lambda: {10: 1}), \
                patch.object(ba, 'get_landcover_histograms', fake_hist):
            try:
                ba.assign_biotopes(radius_m=100)
            except Exception as exc:
                expect(False, f'biotope auto-assign: {exc}')
        expect(2 not in seen.get('ids', [2]), f'biotope auto-assign skips centroids: {seen.get("ids")}')
    return not failures


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
