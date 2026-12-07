# SPDX-License-Identifier: AGPL-3.0-only
"""
Exercise every query changed for blurred coordinates (coord_privacy.py) on a
SCHEMA-ONLY copy of the real ct_db and pam_db, in a throwaway PostgreSQL.

The real databases are only read (pg_dump -s, no rows). The copy gets
scripts/init_coord_blur applied, a handful of made-up rows, and then the
changed endpoints are called as admin, as a verifier and anonymously; any 500
or SQL error is printed. PostGIS is not available in the embedded server, so
geometry columns become bytea and PostGIS functions/triggers are skipped.

Needs the dev package pgserver (venv/Scripts/python -m pip install pgserver).
    venv/Scripts/python -m scripts.check_coord_blur_schema
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def dump_schemas(out_dir):
    from dotenv import dotenv_values
    from sqlalchemy.engine import make_url
    import pgserver
    env_file = dotenv_values(os.path.join(ROOT, '.env'))
    bin_dir = os.path.join(os.path.dirname(pgserver.__file__), 'pginstall', 'bin')
    paths = {}
    for key in ('CT_DATABASE_URL', 'PAM_DATABASE_URL'):
        u = make_url(env_file[key])
        path = os.path.join(out_dir, f'{key}.sql')
        subprocess.run([os.path.join(bin_dir, 'pg_dump'), '-s', '--no-owner', '--no-privileges',
                        '-h', u.host, '-p', str(u.port or 5432), '-U', u.username,
                        '-d', u.database, '-f', path],
                       env=dict(os.environ, PGPASSWORD=u.password or ''),
                       check=True, timeout=180)
        sql = open(path, encoding='utf-8').read()
        sql = re.sub(r'public\.(geometry|geography)(\([^)]*\))?', 'bytea', sql)
        paths[key] = sql
    return paths, bin_dir


def load(uri, sql, bin_dir):
    """psql without ON_ERROR_STOP: PostGIS-dependent statements just fail."""
    r = subprocess.run([os.path.join(bin_dir, 'psql'), '-q', '-d', uri],
                       input=sql, text=True, capture_output=True, timeout=180)
    errors = [ln for ln in r.stderr.splitlines() if 'ERROR' in ln]
    print(f'  schema loaded, {len(errors)} statement(s) skipped (PostGIS)')


SEED_CT = """
DROP TRIGGER IF EXISTS trg_update_location_geom ON locations;
INSERT INTO locations (id, name, latitude, longitude, photo_count, created_at, visibility_level, is_valid)
VALUES (1, 'Public camera', 49.12345, 24.54321, 0, now(), 0, true),
       (2, 'Hidden camera', 49.2, 24.6, 0, now(), 1, true);
INSERT INTO location_institutions (location_id, institution_id) VALUES (1, 1), (2, 1);
"""
SEED_PAM = """
INSERT INTO locations (location_id, location_name, lat, lon, visibility_level)
VALUES (1, 'Public recorder', 49.12345, 24.54321, 0), (2, 'Hidden recorder', 49.2, 24.6, 1);
INSERT INTO location_institutions (location_id, institution_id) VALUES (1, 1), (2, 1);
INSERT INTO species (species_id, scientific_name, common_name_uk, common_name_en)
VALUES (1, 'Strix aluco', 'Сова сіра', 'Tawny owl');
"""


def main():
    import pgserver
    from sqlalchemy import create_engine, text
    tmp = tempfile.mkdtemp(prefix='coordblur_check_')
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
            with create_engine(u).begin() as c:
                for stmt in filter(str.strip, seed.split(';')):
                    c.execute(text(stmt))

        # Point EVERYTHING at the copy before config.py reads .env (load_dotenv
        # does not override variables that are already set).
        os.environ.update({'CT_DATABASE_URL': ct_uri, 'PAM_DATABASE_URL': pam_uri,
                           'DATABASE_URL': 'sqlite:///:memory:',
                           'GEODATA_DATABASE_URI': pam_uri, 'SDM_DATABASE_URL': pam_uri})

        from scripts import init_coord_blur
        for name in ('ct', 'pam'):
            init_coord_blur.run(name, apply=True, recompute=False)

        check_endpoints(ct_uri, pam_uri)
    finally:
        try:
            srv.cleanup()
        except Exception:
            pass
        shutil.rmtree(tmp, ignore_errors=True)


def check_endpoints(ct_uri, pam_uri):
    from flask import g
    from app import create_app
    from app.extensions import db
    from app.models import Institution, Role, User, UserInstitution
    app = create_app('testing')
    assert app.config['CT_DATABASE_URI'] == ct_uri and app.config['PAM_DATABASE_URI'] == pam_uri
    failures = []
    with app.app_context():
        db.create_all()
        inst = Institution(id=1, name_uk='Заповідник', code='RSV')
        db.session.add(inst)
        users = {}
        for login, role, manages in (('admin', 'admin', False), ('boss', 'manager', True),
                                     ('verif', 'ct_verifier', False), ('pverif', 'pam_verifier', False),
                                     ('analyst', 'analyst', False)):
            r = Role.query.filter_by(name=role).first() or Role(name=role)
            u = User(username=login, email=f'{login}@example.test', password_hash='x')
            u.roles.append(r)
            u.institution_links.append(UserInstitution(
                institution_id=1, can_view_ct=True, can_view_pam=True,
                can_manage_ct=manages, can_manage_pam=manages,
                can_export_ct=role in ('analyst', 'manager'), can_export_pam=role in ('analyst', 'manager')))
            db.session.add(u)
            users[login] = u
        db.session.commit()

        win = 'start_date=2025-01-01&end_date=2026-12-31'
        endpoints = [
            '/uk/camera-traps/api/stats/locations?' + win,
            '/uk/camera-traps/api/stats/distribution-map?species_id=1&' + win,
            '/uk/camera-traps/api/location/1',
            '/uk/camera-traps/api/gap-analysis/grid?' + win,
            '/uk/api/pam/get-locations-map?' + win,
            '/uk/api/pam/get-unique-points?species=Strix+aluco&' + win,
            '/uk/pam/manage-locations',
            '/uk/api/pam/locations-with-status',
            '/uk/api/pam/gap-analysis/grid?' + win,
            '/uk/api/pam/cooccurrence/run?species=Strix+aluco&' + win,
            '/uk/api/pam/cooccurrence/sweep?species=Strix+aluco&' + win,
            '/uk/api/pam/data-preview?' + win,
            '/uk/api/pam/export-detailed-data?species=Strix+aluco&' + win,
        ]
        for who in (None, 'verif', 'pverif', 'boss', 'analyst', 'admin'):
            cl = app.test_client()
            if who:
                with cl.session_transaction() as sess:
                    sess['_user_id'] = str(users[who].id)
                    sess['_fresh'] = True
            for url in endpoints:
                g.pop('_login_user', None)
                method = cl.post if 'cooccurrence' in url else cl.get
                resp = method(url)
                flag = 'FAIL' if resp.status_code >= 500 else 'ok'
                if flag == 'FAIL':
                    failures.append((who, url))
                print(f'{flag:4} {resp.status_code} {who or "anon":8} {url.split("?")[0]}')
    print('\nFAILURES:' if failures else '\nno 500s', failures or '')
    return not failures


if __name__ == '__main__':
    main()
