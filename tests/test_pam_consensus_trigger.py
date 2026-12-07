# SPDX-License-Identifier: AGPL-3.0-only
"""The pam_db trigger of migration 0012 and the verifier weights admin page
on a real (throwaway) PostgreSQL.

Needs the optional dev package ``pgserver`` (embedded PostgreSQL binaries:
``venv/Scripts/python -m pip install pgserver``); skipped without it.
Checks the trigger against app/pam/consensus.closing_decision, the same rule
in Python, on hand-made cases and on random ones.
"""
import os
import random
import shutil
import tempfile

import pytest

pgserver = pytest.importorskip('pgserver')
from sqlalchemy import create_engine, text  # noqa: E402

from app.pam.consensus import closing_decision, verifier_weight  # noqa: E402

pytestmark = pytest.mark.integration

MIGRATION = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                         '0012_weighted_consensus.sql')

SCHEMA = """
CREATE TABLE segments (
    id SERIAL PRIMARY KEY, species_id INTEGER NOT NULL,
    status VARCHAR DEFAULT 'pending', verification_count INTEGER DEFAULT 0,
    positive_verifications INTEGER DEFAULT 0, detection_id BIGINT);
CREATE TABLE segment_verifications (
    id SERIAL PRIMARY KEY,
    segment_id INTEGER NOT NULL REFERENCES segments(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL, verification_result INTEGER,
    verified_at TIMESTAMP DEFAULT now(), UNIQUE (segment_id, user_id));
CREATE TABLE species (
    species_id INTEGER PRIMARY KEY, common_name_uk TEXT, common_name_en TEXT,
    scientific_name TEXT);
INSERT INTO species VALUES (7, 'Сова сіра', 'Tawny owl', 'Strix aluco');
CREATE TABLE detection_verification_map (
    detection_id BIGINT NOT NULL, segment_id INTEGER NOT NULL,
    verification_result SMALLINT, positive_votes INTEGER DEFAULT 0,
    PRIMARY KEY (detection_id, segment_id), UNIQUE (detection_id));
"""
TRIGGER = """
CREATE TRIGGER trg_update_segment_stats AFTER INSERT OR DELETE OR UPDATE
ON segment_verifications FOR EACH ROW EXECUTE FUNCTION update_segment_stats();
"""

SP = 7
NEWBIE = (10, 10)        # n, confirmed -> 0.5 at k = 10
EXPERT = (1000, 990)     # -> 0.980


@pytest.fixture(scope='module')
def engine():
    root = tempfile.mkdtemp(prefix='pamtrg_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    eng = create_engine(srv.get_uri())
    with eng.begin() as c:
        c.exec_driver_sql(SCHEMA)
        c.exec_driver_sql(open(MIGRATION, encoding='utf-8').read())
        c.exec_driver_sql(TRIGGER)
    yield eng
    eng.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def db(engine):
    with engine.begin() as c:
        c.execute(text('TRUNCATE segments, segment_verifications, detection_verification_map, '
                       'pam_settings, pam_verifier_weights RESTART IDENTITY CASCADE'))
    return engine


def weights(c, records):
    for user, (n, conf) in records.items():
        c.execute(text('INSERT INTO pam_verifier_weights (user_id, species_id, n, confirmed) '
                       'VALUES (:u, :s, :n, :c)'), {'u': user, 's': SP, 'n': n, 'c': conf})


def segment(c, detection=None):
    return c.execute(text('INSERT INTO segments (species_id, detection_id) VALUES (:s, :d) '
                          'RETURNING id'), {'s': SP, 'd': detection}).scalar()


def vote(c, seg, user, v):
    c.execute(text("""
        INSERT INTO segment_verifications (segment_id, user_id, verification_result)
        VALUES (:s, :u, :v)
        ON CONFLICT (segment_id, user_id) DO UPDATE SET verification_result = EXCLUDED.verification_result
    """), {'s': seg, 'u': user, 'v': v})


def status(c, seg):
    return c.execute(text('SELECT status FROM segments WHERE id = :s'), {'s': seg}).scalar()


def test_without_weights_the_majority_rule_applies(db):
    with db.begin() as c:
        seg = segment(c)
        vote(c, seg, 1, 1)
        assert status(c, seg) == 'pending'
        vote(c, seg, 2, 1)
        assert status(c, seg) == 'completed'


def test_two_newcomers_wait_and_a_third_closes(db):
    with db.begin() as c:
        weights(c, {1: NEWBIE, 2: NEWBIE, 3: NEWBIE, 9: EXPERT})
        seg = segment(c, detection=55)
        vote(c, seg, 1, 1)
        vote(c, seg, 2, 1)
        assert status(c, seg) == 'pending'      # 0.5 + 0.5 < 1.49
        dvm = c.execute(text('SELECT verification_result, positive_votes FROM '
                             'detection_verification_map WHERE detection_id = 55')).one()
        assert dvm == (None, 2)
        vote(c, seg, 3, 1)
        assert status(c, seg) == 'completed'    # 1.5 >= 1.49
        assert c.execute(text('SELECT verification_result FROM detection_verification_map '
                              'WHERE detection_id = 55')).scalar() == 1


def test_two_experts_close_and_expert_plus_newcomer_waits(db):
    with db.begin() as c:
        weights(c, {1: NEWBIE, 8: EXPERT, 9: EXPERT})
        a = segment(c)
        vote(c, a, 8, 0)
        vote(c, a, 9, 0)
        assert status(c, a) == 'completed'      # 1.96, rejected
        b = segment(c)
        vote(c, b, 8, 1)
        vote(c, b, 1, 1)
        assert status(c, b) == 'pending'        # 0.98 + 0.5 = 1.48


def test_unknown_person_weighs_nothing(db):
    with db.begin() as c:
        weights(c, {9: EXPERT})
        seg = segment(c)
        vote(c, seg, 9, 1)
        vote(c, seg, 42, 1)                     # no record on this species
        assert status(c, seg) == 'pending'


def test_closed_segment_is_not_reopened_by_a_correction(db):
    with db.begin() as c:
        seg = segment(c)
        vote(c, seg, 1, 1)
        vote(c, seg, 2, 1)                      # closed by the majority rule (no weights)
        assert status(c, seg) == 'completed'
        weights(c, {1: NEWBIE, 2: NEWBIE})
        vote(c, seg, 2, 1)                      # same answer re-sent
        assert status(c, seg) == 'completed'
        vote(c, seg, 2, 0)                      # majority lost: reopens, as before
        assert status(c, seg) == 'pending'


def test_settings_threshold_mode_and_bad_values(db):
    with db.begin() as c:
        weights(c, {1: NEWBIE, 2: NEWBIE})
        c.execute(text("INSERT INTO pam_settings (key, value) VALUES "
                       "('weighted_consensus_threshold', '1.0')"))
        seg = segment(c)
        vote(c, seg, 1, 1)
        vote(c, seg, 2, 1)
        assert status(c, seg) == 'completed'    # 1.0 >= 1.0

        c.execute(text("UPDATE pam_settings SET value = 'abc'"))
        seg = segment(c)
        vote(c, seg, 1, 1)
        vote(c, seg, 2, 1)
        assert status(c, seg) == 'pending'      # bad value -> default 1.49

        c.execute(text("UPDATE pam_settings SET value = '9'"))   # out of range -> default
        c.execute(text("INSERT INTO pam_settings (key, value) VALUES ('verifier_experience_k', '0')"))
        seg = segment(c)
        vote(c, seg, 1, 1)
        vote(c, seg, 2, 1)
        assert status(c, seg) == 'completed'    # k 0: 1.0 + 1.0 >= 1.49

        c.execute(text("DELETE FROM pam_settings"))
        c.execute(text("INSERT INTO pam_settings (key, value) VALUES ('consensus_mode', 'majority')"))
        seg = segment(c)
        vote(c, seg, 1, 1)
        vote(c, seg, 2, 1)
        assert status(c, seg) == 'completed'


def test_unknown_votes_do_not_count(db):
    with db.begin() as c:
        weights(c, {8: EXPERT, 9: EXPERT})
        seg = segment(c)
        vote(c, seg, 8, 1)
        vote(c, seg, 9, 2)
        assert status(c, seg) == 'pending'


def test_trigger_matches_python_on_random_segments(db):
    rnd = random.Random(20261207)
    users = list(range(1, 13))
    records = {u: (n, rnd.randint(0, n)) for u in users
               for n in [rnd.choice([0, 3, 10, 40, 200, 2000])] if n}
    k = 10.0
    with db.begin() as c:
        weights(c, records)
        for _ in range(300):
            seg = segment(c)
            voters = rnd.sample(users, rnd.randint(1, 6))
            votes, closed = {}, False

            def weight_of(u):
                return verifier_weight(records[u][1], records[u][0], k) if u in records else 0.0
            for u in voters:
                votes[u] = rnd.choice([0, 1, 1])
                vote(c, seg, u, votes[u])
                # Each vote sees the status the previous one left (closed -> majority only).
                closed = closing_decision(votes, weight_of, closed=closed) is not None
                assert status(c, seg) == ('completed' if closed else 'pending'), votes


# ── Admin page /<lang>/pam/admin/verifier-weights ───────────────────────────

@pytest.fixture
def pam_engine(db, monkeypatch):
    import app.pam.weights_routes as wr
    from app.pam import pam_settings
    monkeypatch.setattr(wr, 'get_pam_engine', lambda: db)
    pam_settings.forget()
    yield db
    pam_settings.forget()


def test_page_is_admin_only(app, auth_client, pam_engine):
    r = auth_client(role='manager').get('/uk/pam/admin/verifier-weights')
    assert r.status_code in (302, 403)


def test_page_shows_people_and_weights(app, auth_client, make_user, pam_engine):
    admin = auth_client(role='admin')
    u1 = make_user(username='newbie')
    u2 = make_user(username='expert')
    with pam_engine.begin() as c:
        weights(c, {u1.id: NEWBIE, u2.id: EXPERT})
        seg = segment(c)
        vote(c, seg, u1.id, 1)
        vote(c, seg, u2.id, 1)
    r = admin.get('/uk/pam/admin/verifier-weights')
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert 'expert' in html and 'newbie' in html and 'Сова сіра' in html
    assert '0.980' in html and '0.500' in html
    assert 'Сегментів, що чекають, з двома й більше голосами' in html


def test_page_without_tables(app, auth_client, monkeypatch):
    import app.pam.weights_routes as wr
    eng = create_engine('sqlite:///:memory:')
    monkeypatch.setattr(wr.vw, 'table_ready', lambda conn: False)
    monkeypatch.setattr(wr.ps, 'table_ready', lambda conn: False)
    monkeypatch.setattr(wr, 'get_pam_engine', lambda: eng)
    r = auth_client(role='admin').get('/uk/pam/admin/verifier-weights')
    assert r.status_code == 200
    assert 'Таблиці ваг ще немає' in r.get_data(as_text=True)


def test_save_settings_estimate_and_recheck(app, auth_client, make_user, pam_engine):
    admin = auth_client(role='admin')
    u1, u2 = make_user(username='a1'), make_user(username='a2')
    with pam_engine.begin() as c:
        weights(c, {u1.id: NEWBIE, u2.id: NEWBIE})
        seg = segment(c)
        vote(c, seg, u1.id, 1)
        vote(c, seg, u2.id, 1)
        assert status(c, seg) == 'pending'
    est = admin.get('/uk/pam/admin/verifier-weights/estimate?threshold=1.0&k=10').get_json()
    assert est['pending_total'] == 1
    assert est['close_now_old'] == 0 and est['close_now_new'] == 1
    assert est['close_now_species'][0]['yes'] == 1
    assert {g['login'] for g in est['gained']} == {'a1', 'a2'}
    bad = admin.get('/uk/pam/admin/verifier-weights/estimate?threshold=0.2')
    assert bad.status_code == 400

    r = admin.post('/uk/pam/admin/verifier-weights/settings', data={'threshold': '1.0', 'k': '10'})
    assert r.status_code == 302
    with pam_engine.connect() as c:
        stored = dict(c.execute(text('SELECT key, value FROM pam_settings')).fetchall())
    assert stored == {'weighted_consensus_threshold': '1.0'}     # k unchanged -> not written
    admin.post('/uk/pam/admin/verifier-weights/settings', data={'threshold': '7'})
    with pam_engine.connect() as c:
        assert c.execute(text('SELECT value FROM pam_settings WHERE key = '
                              "'weighted_consensus_threshold'")).scalar() == '1.0'

    admin.post('/uk/pam/admin/verifier-weights/recheck')
    with pam_engine.connect() as c:
        assert status(c, seg) == 'completed'


def test_refresh_fills_weights_from_votes(app, pam_engine):
    from app.pam import verifier_weights as vw
    with pam_engine.begin() as c:
        for _ in range(3):
            seg = segment(c)
            vote(c, seg, 1, 1)
            vote(c, seg, 2, 1)
            vote(c, seg, 4, 1)
            vote(c, seg, 3, 0)
        split = segment(c)               # 1 vs 1: each is graded against the other (as in CT)
        vote(c, split, 5, 1)
        vote(c, split, 6, 0)
        tie = segment(c)                 # 7 and 8 see a 1:1 tie among the others: not graded
        vote(c, tie, 7, 1)
        vote(c, tie, 8, 1)
        vote(c, tie, 9, 0)
    assert vw.refresh(pam_engine) == 7
    with pam_engine.connect() as c:
        rows = {(u, n, conf) for u, _s, n, conf in vw.records(c)}
    assert rows == {(1, 3, 3), (2, 3, 3), (4, 3, 3), (3, 3, 0), (5, 1, 0), (6, 1, 0),
                    (9, 1, 0)}
