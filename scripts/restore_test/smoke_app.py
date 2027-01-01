# SPDX-License-Identifier: AGPL-3.0-only
"""Open the main pages of biomon as an admin on the local copy. Run through the launcher:
    venv/Scripts/python scripts/local_db.py scripts.restore_test.smoke_app
"""
import time

from sqlalchemy import text

from app import create_app
from app.extensions import db

PAGES = ['/uk/', '/uk/camera-traps/', '/uk/camera-traps/identify', '/uk/camera-traps/gallery',
         '/uk/camera-traps/admin/species', '/uk/camera-traps/manage-locations',
         '/uk/camera-traps/analysis/gap-analysis',
         '/uk/camera-traps/api/next-observation-for-identification',
         '/uk/pam', '/uk/pam/verification/verify', '/uk/pam/manage-locations', '/uk/pam/admin/species',
         '/uk/pam/soundscape', '/uk/pam/gap-analysis', '/uk/admin/users', '/uk/docs/']

app = create_app()
with app.app_context():
    print('main database:', db.session.execute(text('select current_database(), inet_server_port()')).one())
    admin = db.session.execute(text(
        "select u.id from \"user\" u join user_roles ur on ur.user_id = u.id join role r on r.id = ur.role_id "
        "where r.name = 'admin' order by u.id limit 1")).scalar()
client = app.test_client()
with client.session_transaction() as s:
    s['_user_id'], s['_fresh'] = str(admin), True
bad = 0
for page in PAGES:
    t = time.time()
    r = client.get(page, follow_redirects=True)
    bad += r.status_code != 200
    print(r.status_code, f'{time.time() - t:5.1f} s', f'{len(r.data):>9}', page, '' if r.request.path == page else '-> ' + r.request.path)
print('FAILED' if bad else 'OK', bad)
