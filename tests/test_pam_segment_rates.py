# SPDX-License-Identifier: AGPL-3.0-only
"""Random choice of verification segments with adaptive thresholds, and its settings page."""
import os
import random
import shutil
import tempfile
from contextlib import contextmanager
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text

from app.pam import pam_settings as ps
from app.pam import segment_rates as sr

RULES = {name: spec[0] for name, spec in ps.SEGMENT_RATES.items()}


# ── pure ─────────────────────────────────────────────────────────────────────

def test_shares_add_up_to_the_budget_and_rare_species_get_more():
    expected = {1: 10000, 2: 10000, 3: 5}
    weights = {1: sr.need(0, False, RULES), 2: sr.need(0, True, RULES), 3: sr.need(0, True, RULES)}
    p, share = sr.thresholds(expected, weights, 225)
    assert sum(expected[s] * p[s] for s in p) == pytest.approx(225, abs=0.01)
    assert p[3] == 1.0                                    # fewer detections than its share: all of them
    assert share[2] == pytest.approx(10 * share[1])


def test_need_falls_with_what_is_known_but_never_to_zero():
    assert [round(sr.need(n, False, RULES), 2) for n in (0, 15, 30, 500)] == [1, 0.5, 0.2, 0.2]
    assert sr.need(30, True, RULES) == pytest.approx(2)


def test_few_detections_are_all_kept_and_unexpected_ones_do_not_break():
    p, _share = sr.thresholds({1: 3, 2: 0}, {1: 1.0, 2: 1.0}, 200)
    assert p == {1: 1.0}


@pytest.mark.parametrize('cut,expected', [(0, 1), (100, 1), (150, 0.5), (200, 0), (900, 0)])
def test_brake(cut, expected):
    assert sr.brake(cut, 100) == expected


def test_draw_is_random_with_the_given_probability_and_respects_the_limit():
    rows = [{'species_id': 1, 'recording_id': i, 'detection_id': i, 'start_s': 0} for i in range(5000)]
    kept = sr.draw(rows, {1: 0.1}, {1: 10 ** 6}, random.Random(3))
    assert 400 < len(kept) < 600 and {r['selection_probability'] for r in kept} == {0.1}
    capped = sr.draw(rows, {1: 0.1}, {1: 7}, random.Random(3))
    assert len(capped) == 7 and max(r['recording_id'] for r in capped) > 1000    # not the first seven
    assert sr.draw(rows, {}, {}) == [] and sr.draw(rows, {1: 1.0}, {1: 0}) == []


def test_distance_and_season():
    assert sr.distance_km((49.84, 24.03), (50.45, 30.52)) == pytest.approx(468, rel=0.02)
    assert sr.month_in_season(2, '02-15', '06-30') and not sr.month_in_season(12, '02-15', '06-30')
    assert sr.month_in_season(1, '11-01', '02-01') and not sr.month_in_season(6, '11-01', '02-01')


# ── on PostgreSQL ────────────────────────────────────────────────────────────

SCHEMA = """
CREATE TABLE locations (location_id int PRIMARY KEY, location_name text, lat real, lon real);
CREATE TABLE species (species_id int PRIMARY KEY, scientific_name text, common_name_uk text, common_name_en text,
    redbook2021 text, audio_min_confidence numeric DEFAULT 0.5, audio_verify_percent numeric(5,2) NOT NULL DEFAULT 1,
    audio_season_from char(5) DEFAULT '01-01', audio_season_to char(5) DEFAULT '12-31');
CREATE TABLE recordings (recording_id serial PRIMARY KEY, location_id int, datetime_start timestamptz,
    duration_minutes numeric);
CREATE TABLE detections (detection_id serial PRIMARY KEY, recording_id int, species_id int, confidence real);
CREATE TABLE segments (id serial PRIMARY KEY, species_id int, recording_id int, status text DEFAULT 'pending',
    selection_method text, upload_date timestamp DEFAULT now());
CREATE TABLE segment_verifications (segment_id int, user_id int, verified_at timestamp DEFAULT now());
CREATE TABLE audio_uploads (id serial PRIMARY KEY, location_id int, recording_id int, recorded_at timestamptz,
    uploaded_at timestamptz DEFAULT now(), duration_s real);
CREATE TABLE pam_settings (key text PRIMARY KEY, value text, updated_at timestamp, updated_by text);
INSERT INTO locations VALUES (1, 'NEAR', 49.9, 23.7), (2, 'HERE', 49.95, 23.75), (3, 'FAR', 48.0, 30.0), (4, 'NOWHERE', NULL, NULL);
INSERT INTO species (species_id, scientific_name, common_name_uk, redbook2021, audio_verify_percent) VALUES
    (1, 'Parus major', 'Синиця', NULL, 1), (2, 'Glaucidium passerinum', 'Сичик', 'rare', 1), (3, 'Hyla', 'Квакша', NULL, 1),
    (4, 'Noise', NULL, NULL, 0);
UPDATE species SET audio_season_from = '02-15', audio_season_to = '06-30' WHERE species_id = 3;
INSERT INTO recordings (location_id, datetime_start, duration_minutes) VALUES
    (1, '2025-12-10 12:00+02', 6000), (3, '2024-12-10 12:00+02', 54000), (1, '2025-06-10 12:00+03', 6000);
INSERT INTO detections (recording_id, species_id, confidence) SELECT 1, 1, 0.9 FROM generate_series(1, 1000);
INSERT INTO detections (recording_id, species_id, confidence) SELECT 1, 1, 0.3 FROM generate_series(1, 50);
INSERT INTO detections (recording_id, species_id, confidence) SELECT 2, 2, 0.9 FROM generate_series(1, 100);
INSERT INTO detections (recording_id, species_id, confidence) SELECT 1, 3, 0.9 FROM generate_series(1, 100);
"""
SQL = os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations', '0023_segment_rates.sql')


@pytest.fixture(scope='module')
def server():
    pgserver = pytest.importorskip('pgserver')
    root = tempfile.mkdtemp(prefix='pamrates_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    yield engine
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def pg(app, server, monkeypatch):
    monkeypatch.setattr(sr, 'TIME_ZONE', 'EET-2EEST,M3.5.0/3,M10.5.0/4')    # pgserver has no zone files
    with server.begin() as c:
        c.exec_driver_sql('DROP SCHEMA public CASCADE; CREATE SCHEMA public;' + SCHEMA)
        for _twice in range(2):                           # idempotent
            c.exec_driver_sql(open(SQL, encoding='utf-8').read().replace('BEGIN;', '').replace('COMMIT;', ''))
    ps.forget()
    sr._history.clear()
    with app.app_context():
        yield server
    ps.forget()
    sr._history.clear()


@pytest.mark.integration
def test_migration_makes_the_old_default_automatic_and_keeps_set_values(pg):
    with pg.begin() as c:
        assert c.exec_driver_sql('SELECT audio_verify_percent FROM species ORDER BY 1').scalars().all() == [0, None, None, None]
        c.exec_driver_sql('UPDATE species SET audio_verify_percent = 1 WHERE species_id = 1')
        c.exec_driver_sql(open(SQL, encoding='utf-8').read().replace('BEGIN;', '').replace('COMMIT;', ''))
        assert c.exec_driver_sql('SELECT audio_verify_percent FROM species WHERE species_id = 1').scalar() == 1


@pytest.mark.integration
def test_place_uses_neighbours_month_season_and_fixed_values(pg):
    with pg.connect() as c:
        here, nowhere = sr.place(c, 2, 12), sr.place(c, 4, 12)
    # 100 h nearby with 1000 detections, 1000 h in all; prior 300 h; 720 h of audio
    assert here['expected'][1] == pytest.approx((1000 + 300) / 400 * 720)
    assert here['neighbours'] == 2 and nowhere['neighbours'] == 1
    assert nowhere['expected'][1] == pytest.approx(720)            # no neighbours: the database-wide rate
    assert 3 not in here['expected']                               # a frog in December
    assert here['probability'][4] == 0 and 4 not in here['room']   # switched off by hand
    assert here['probability'][2] > here['probability'][1]


@pytest.mark.integration
def test_closed_and_already_cut_segments_lower_the_need_old_queue_does_not(pg):
    def weight_share():
        with pg.connect() as c:
            r = sr.place(c, 2, 12)
        return r['have'].get(1, 0), r['share'][1] / r['share'][2], r['cut_recently']
    with pg.begin() as c:
        c.exec_driver_sql("INSERT INTO segments (species_id, recording_id, status, selection_method) SELECT 1, 1, 'pending', 'random' FROM generate_series(1, 40)")
    assert weight_share() == (0, pytest.approx(0.1), 0)            # the old waiting queue
    with pg.begin() as c:
        c.exec_driver_sql("UPDATE segments SET status = 'archived' WHERE id <= 15")
    assert weight_share() == (15, pytest.approx(0.05), 0)
    with pg.begin() as c:
        c.exec_driver_sql("UPDATE segments SET selection_probability = 0.1 WHERE id > 25")
    assert weight_share() == (30, pytest.approx(0.02), 15)


@pytest.mark.integration
def test_budget_follows_the_votes_within_limits(pg):
    with pg.begin() as c:
        assert sr.pace(c, RULES)['budget'] == 200
        c.exec_driver_sql("INSERT INTO segment_verifications (segment_id, user_id) SELECT 1, 1 FROM generate_series(1, 1000)")
        c.exec_driver_sql("INSERT INTO segment_verifications SELECT 1, 1, now() - interval '40 days' FROM generate_series(1, 500)")
        assert sr.pace(c, RULES)['budget'] == 500
        assert sr.pace(c, {**RULES, 'budget_max': 300})['budget'] == 300
        assert sr.pace(c, {**RULES, 'window_days': 60})['budget'] == 750


@contextmanager
def _engine(pg):
    with patch('app.pam.segment_rates_routes.get_pam_engine', return_value=pg):
        yield


@pytest.mark.integration
def test_settings_page_estimate_and_save(pg, auth_client):
    client = auth_client(role='admin')
    with pg.begin() as c:                              # a budget that does not cover everything
        ps.put(c, 'auto_segment_budget_min', 20, 'test')
    with _engine(pg):
        page = client.get('/uk/pam/admin/segment-selection')
        assert page.status_code == 200
        html = page.get_data(as_text=True)
        assert all(f'name="{name}"' in html for name in ps.SEGMENT_RATES)      # every coefficient is there
        url = '/uk/pam/admin/segment-selection/estimate?location=2&month=12'
        r = client.get(url + '&rare_factor=1').get_json()
        rows = {x['species']: x for x in r['rows']}
        assert rows['Сичик']['rare'] and rows['Сичик']['n_new'] < rows['Сичик']['n_old']
        assert client.get(url + '&rare_factor=0').status_code == 400
        assert client.get(url + '&budget_min=5000').status_code == 400         # above the maximum
        assert client.get(url.replace('month=12', 'month=13')).status_code == 400
        with pg.connect() as c:
            assert c.execute(text('SELECT count(*) FROM pam_settings')).scalar() == 1    # nothing saved
        client.post('/uk/pam/admin/segment-selection/settings', data={'rare_factor': '4,5', 'enough': '30'})
        with pg.connect() as c:                                                # only what changed
            assert c.execute(text("SELECT key, value FROM pam_settings WHERE updated_by <> 'test'")).fetchall() == [('auto_segment_rare_factor', '4.5')]
            assert ps.segment_rates(c)['rare_factor'] == 4.5
        client.post('/uk/pam/admin/segment-selection/settings', data={'rare_factor': '7', 'radius_km': '-3'})
        with pg.connect() as c:
            ps.forget()
            assert ps.segment_rates(c)['rare_factor'] == 4.5                   # all or nothing


def test_settings_page_is_for_admins(auth_client):
    client = auth_client(role='manager')
    for path in ('', '/estimate?location=1&month=1'):
        assert client.get('/uk/pam/admin/segment-selection' + path).status_code in (302, 403)
