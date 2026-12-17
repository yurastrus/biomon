# SPDX-License-Identifier: AGPL-3.0-only
"""
Read-only smoke test of every GET page and API of the CT, PAM, SDM and docs
modules on a running deployment, as an admin, through Flask's test client.

Routes without URL parameters are called as they are; routes with <int:...>
parameters get a real id from the databases where one is known (location,
observation, photo, institution, segment ...), otherwise they are skipped.
Routes that download big files, start jobs or log out are skipped by name.
Any 5xx or exception is listed; exit code 1 if there is one.

    venv/bin/python -m scripts.smoke_module_routes [--prefix /uk/camera-traps] [--user LOGIN]

Works in biomon and (copied) in myproject: only create_app and User are used.
"""
import argparse
import re
import sys
import time

SKIP_WORDS = ('download', 'export', 'camtrap', 'backup', 'logout', 'cleanup', 'delete',
              'recalc', 'recompute', 'start', 'run', 'stream', 'raw', 'zip', 'kml', 'gpx',
              'docx', 'csv', 'xlsx', 'gif', 'sample-upload/prepare')
PREFIXES = ('/<lang_code>/camera-traps', '/<lang_code>/api/camera-traps', '/<lang_code>/pam',
            '/<lang_code>/api/pam', '/<lang_code>/sdm', '/<lang_code>/api/sdm', '/<lang_code>/docs',
            '/<lang_code>/admin')


def sample_ids():
    """One real id per parameter name, read from ct_db / pam_db (read only)."""
    from sqlalchemy import create_engine, text
    from flask import current_app
    ids = {}
    queries = {
        'CT_DATABASE_URI': {
            'location_id': 'SELECT id FROM locations ORDER BY photo_count DESC NULLS LAST LIMIT 1',
            'observation_id': "SELECT id FROM observations WHERE status = 'completed' ORDER BY id DESC LIMIT 1",
            'obs_id': "SELECT id FROM observations WHERE status = 'completed' ORDER BY id DESC LIMIT 1",
            'photo_id': 'SELECT id FROM photos ORDER BY id DESC LIMIT 1',
            'species_id': "SELECT id FROM species WHERE scientific_name = 'Capreolus capreolus' LIMIT 1",
            'batch_id': 'SELECT id FROM upload_batches ORDER BY id DESC LIMIT 1',
            'deployment_id': 'SELECT id FROM deployments ORDER BY id DESC LIMIT 1',
        },
        'PAM_DATABASE_URI': {
            'segment_id': 'SELECT segment_id FROM segments ORDER BY segment_id DESC LIMIT 1',
            'recording_id': 'SELECT recording_id FROM recordings ORDER BY recording_id DESC LIMIT 1',
        },
    }
    for key, qs in queries.items():
        uri = current_app.config.get(key)
        if not uri:
            continue
        eng = create_engine(uri)
        with eng.connect() as c:
            for name, sql in qs.items():
                try:
                    v = c.execute(text(sql)).scalar()
                    if v is not None:
                        ids[name] = v
                except Exception:
                    c.rollback()
        eng.dispose()
    ids.setdefault('institution_id', 1)
    ids.setdefault('id', ids.get('location_id'))
    ids.setdefault('i', 0)
    ids.setdefault('index', 0)
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--prefix', action='append', help='only rules starting with this (after /uk)')
    ap.add_argument('--user', help='admin login (default: first admin)')
    args = ap.parse_args()

    from flask import g
    from app import create_app
    app = create_app()
    app.config['WTF_CSRF_ENABLED'] = False
    failures, skipped, done = [], 0, 0
    with app.app_context():
        from app.models import User
        users = User.query.all()
        admin = next((u for u in users if (args.user and u.username == args.user)
                      or (not args.user and u.has_role('admin'))), None)
        if admin is None:
            sys.exit('no admin user found')
        ids = sample_ids()
        client = app.test_client()
        with client.session_transaction() as sess:
            sess['_user_id'] = str(admin.id)
            sess['_fresh'] = True

        rules = sorted(app.url_map.iter_rules(), key=lambda r: r.rule)
        for rule in rules:
            if 'GET' not in rule.methods or not rule.rule.startswith(PREFIXES):
                continue
            path = rule.rule
            if args.prefix and not any(path.replace('<lang_code>', 'uk').startswith(p) for p in args.prefix):
                continue
            if any(w in path.lower() for w in SKIP_WORDS):
                skipped += 1
                continue
            url, ok = path.replace('<lang_code>', 'uk'), True
            for m in re.finditer(r'<(?:(\w+):)?(\w+)>', url):
                conv, name = m.group(1), m.group(2)
                if name in ids and conv in (None, 'int', 'string'):
                    url = url.replace(m.group(0), str(ids[name]), 1)
                else:
                    ok = False
            if not ok:
                skipped += 1
                continue
            g.pop('_login_user', None)
            t0 = time.time()
            try:
                resp = client.get(url)
                code = resp.status_code
                resp.close()
            except Exception as exc:
                code = f'EXC {type(exc).__name__}: {str(exc)[:120]}'
            dt = time.time() - t0
            done += 1
            bad = not isinstance(code, int) or code >= 500
            if bad:
                failures.append((url, code))
            print(f'{"FAIL" if bad else "ok  "} {code} {dt:5.1f}s {url}', flush=True)
    print(f'\n{done} called, {skipped} skipped, {len(failures)} failure(s)')
    for f in failures:
        print('  ', *f)
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
