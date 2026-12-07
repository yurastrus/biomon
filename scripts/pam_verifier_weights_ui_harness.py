# SPDX-License-Identifier: AGPL-3.0-only
"""Local UI harness for /<lang>/pam/admin/verifier-weights (weighted closing rule).

SQLite main DB and a throwaway embedded PostgreSQL (dev package ``pgserver``)
with synthetic segments and votes, migration 0012 and its trigger applied:
touches no real database. Serves on http://127.0.0.1:5085; open /__login
first (logs in a fake admin, lands on the page).

    venv/Scripts/python scripts/pam_verifier_weights_ui_harness.py
"""
import os
import random
import sys
import tempfile
from unittest.mock import MagicMock, patch

os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
os.environ.setdefault('SECRET_KEY', 'harness')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import pgserver  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

patch('app.camera_traps.database.create_engine', return_value=MagicMock()).start()

SCHEMA = """
CREATE TABLE species (species_id INTEGER PRIMARY KEY, common_name_uk TEXT,
                      common_name_en TEXT, scientific_name TEXT);
CREATE TABLE segments (id SERIAL PRIMARY KEY, species_id INTEGER NOT NULL,
    status VARCHAR DEFAULT 'pending', verification_count INTEGER DEFAULT 0,
    positive_verifications INTEGER DEFAULT 0, detection_id BIGINT);
CREATE TABLE segment_verifications (id SERIAL PRIMARY KEY,
    segment_id INTEGER NOT NULL REFERENCES segments(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL, verification_result INTEGER,
    verified_at TIMESTAMP DEFAULT now(), UNIQUE (segment_id, user_id));
CREATE TABLE detection_verification_map (detection_id BIGINT NOT NULL,
    segment_id INTEGER NOT NULL, verification_result SMALLINT,
    positive_votes INTEGER DEFAULT 0, PRIMARY KEY (detection_id, segment_id),
    UNIQUE (detection_id));
"""
TRIGGER = """CREATE TRIGGER trg_update_segment_stats AFTER INSERT OR DELETE OR UPDATE
ON segment_verifications FOR EACH ROW EXECUTE FUNCTION update_segment_stats();"""
SPECIES = [(1, 'Ропуха зелена', 'Green toad', 'Bufotes viridis'),
           (2, 'Часничниця', 'Spadefoot', 'Pelobates fuscus'),
           (3, 'Жаба ставкова', 'Pool frog', 'Pelophylax lessonae'),
           (4, 'Сова сіра', 'Tawny owl', 'Strix aluco'),
           (5, 'Сичик-горобець', 'Pygmy owl', 'Glaucidium passerinum')]
# person id -> (login, probability of a right answer)
PEOPLE = {1: ('olena', 0.97), 2: ('taras', 0.92), 3: ('iryna', 0.88),
          4: ('novachok', 0.75), 5: ('andrii', 0.99), 6: ('marta', 0.85)}

root = tempfile.mkdtemp(prefix='pam_vw_harness_')
srv = pgserver.get_server(root, cleanup_mode='stop')
engine = create_engine(srv.get_uri())
rnd = random.Random(7)
with engine.begin() as c:
    c.exec_driver_sql(SCHEMA)
    c.exec_driver_sql(open(os.path.join(ROOT, 'app', 'pam', 'migrations',
                                        '0012_weighted_consensus.sql'), encoding='utf-8').read())
    c.exec_driver_sql(TRIGGER)
    for sp in SPECIES:
        c.execute(text('INSERT INTO species VALUES (:a, :b, :c, :d)'), dict(zip('abcd', sp)))
    for _ in range(900):
        sp = rnd.choice([1, 1, 2, 2, 3, 3, 4, 5])
        truth = rnd.random() < 0.45
        seg = c.execute(text('INSERT INTO segments (species_id) VALUES (:s) RETURNING id'),
                        {'s': sp}).scalar()
        for uid in rnd.sample(list(PEOPLE), rnd.choice([1, 2, 2, 3])):
            right = rnd.random() < PEOPLE[uid][1] - (0.1 if sp >= 4 else 0)
            c.execute(text('INSERT INTO segment_verifications (segment_id, user_id, '
                           'verification_result) VALUES (:s, :u, :v)'),
                      {'s': seg, 'u': uid, 'v': int(truth == right)})

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.pam import verifier_weights as vw  # noqa: E402

vw.refresh(engine)
patch('app.pam.weights_routes.get_pam_engine', return_value=engine).start()

app = create_app('testing')
assert app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'), 'refusing: not SQLite'
app.config['WTF_CSRF_ENABLED'] = False

with app.app_context():
    from app.models import Role, User
    db.create_all()
    admin_role = Role(name='admin')
    for uid, (login, _p) in PEOPLE.items():
        db.session.add(User(id=uid, username=login, password_hash='x'))
    admin = User(id=100, username='harness_admin', password_hash='x')
    admin.roles.append(admin_role)
    db.session.add(admin)
    db.session.commit()


@app.route('/__login')
def _login():
    from flask import redirect
    from flask_login import login_user
    login_user(db.session.get(User, 100))
    return redirect('/uk/pam/admin/verifier-weights')


if __name__ == '__main__':
    try:
        app.run(port=int(os.environ.get('PORT', 5085)), debug=False, use_reloader=False)
    finally:
        srv.cleanup()
