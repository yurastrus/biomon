# SPDX-License-Identifier: AGPL-3.0-only
"""How segments are selected, and that the accuracy metrics use random ones only."""
import random
import shutil
import tempfile
from datetime import datetime
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text
from werkzeug.datastructures import MultiDict

from app.pam import species_admin
from app.pam.segment_selection import choose_segments, clean_method, species_quota


# ── planner ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize('n,percent,expected', [
    (10, 1, 1), (100, 1, 1), (101, 1, 2), (10000, 1, 100), (700, 1.1, 8),
    (3, 100, 3), (50, 0, 0), (0, 1, 0)])
def test_quota_rounds_up_so_rare_species_get_one(n, percent, expected):
    assert species_quota(n, percent) == expected


def _rows(species, n):
    return [{'species_id': species, 'detection_id': species * 10000 + i,
             'recording_id': species * 10000 + i, 'institution_ids': (1,),
             'recorded_month': 5, 'confidence': 0.9 + i / (10 * n), 'is_redbook': False}
            for i in range(n)]


@pytest.mark.parametrize('percent,priority,rand', [(100, 10, 0), (70, 7, 3), (0, 0, 10)])
def test_split_between_priority_and_random(percent, priority, rand):
    chosen = choose_segments(_rows(1, 1000), [], {1: 1}, percent, random.Random(1))
    methods = [r['selection_method'] for r in chosen]
    assert (methods.count('priority'), methods.count('random')) == (priority, rand)
    assert len({r['detection_id'] for r in chosen}) == 10


def test_default_is_all_priority_and_every_species_is_covered():
    chosen = choose_segments(_rows(1, 500) + _rows(2, 3), [], {1: 1, 2: 1})
    assert [r['species_id'] for r in chosen] == [1] * 5 + [2]
    assert {r['selection_method'] for r in chosen} == {'priority'}


def test_random_part_is_drawn_from_all_detections():
    """The best detection (priority's first pick) must be able to come up at random."""
    rows = _rows(1, 20)
    best = rows[-1]['detection_id']
    hits = sum(any(r['detection_id'] == best and r['selection_method'] == 'random'
                   for r in choose_segments(rows, [], {1: 10}, 50, random.Random(i)))
               for i in range(400))
    assert 5 <= hits <= 40      # expected 400 / 20 = 20


def test_unknown_method_is_dropped():
    assert clean_method('random') == 'random'
    assert clean_method('x') is None and clean_method(None) is None


# ── species form ────────────────────────────────────────────────────────────

def test_species_numbers_default_comma_and_range():
    def parse(**kw):
        return species_admin.parse_form(MultiDict({'scientific_name': 'X y', **kw}), roles=[])
    values, errors = parse()
    assert not errors
    assert (values['audio_min_confidence'], values['audio_verify_percent']) == (0.9, 1)
    values, errors = parse(audio_min_confidence='0,85', audio_verify_percent='2.5')
    assert not errors
    assert (values['audio_min_confidence'], values['audio_verify_percent']) == (0.85, 2.5)
    for bad in ({'audio_min_confidence': '1.2'}, {'audio_verify_percent': 'nan'},
                {'audio_verify_percent': 'abc'}):
        assert len(parse(**bad)[1]) == 1


# ── upload route ────────────────────────────────────────────────────────────

@pytest.mark.parametrize('sent,stored', [('priority', 'priority'), ('random', 'random'),
                                         ('junk', None), (None, None)])
def test_upload_passes_the_method_on(auth_client, sent, stored):
    import io
    data = {'segment': (io.BytesIO(b'RIFFxxxxWAVE'), 'c.wav'), 'species_name': 'Bufo bufo',
            'species_id': '5', 'detection_id': '42', 'recording_id': '10',
            'segment_filename': 'a.flac'}
    if sent:
        data['selection_method'] = sent
    client = auth_client(role='admin')
    with patch('app.pam.routes.get_pam_db_connection'), \
         patch('app.pam.routes.save_and_register_segment', return_value=('saved', 1)) as save:
        assert client.post('/uk/api/pam/sample/upload-segment', data=data,
                           content_type='multipart/form-data').status_code == 200
    assert save.call_args.args[1]['selection_method'] == stored


# ── real PostgreSQL: migration, backfill, metrics ───────────────────────────

SCHEMA = """
CREATE TABLE species (species_id serial PRIMARY KEY, scientific_name text NOT NULL,
    common_name_uk text, common_name_en text);
CREATE TABLE segments (id serial PRIMARY KEY, species_id int, model_id int, filename text,
    confidence_level real, location_name text, recorded_date date, recorded_time time,
    file_path text, upload_date timestamp, status text, recording_id bigint, detection_id bigint,
    classifier_id smallint);
CREATE TABLE detections (detection_id bigint, classifier_id smallint);
CREATE TABLE segment_verifications (id serial PRIMARY KEY, segment_id int, user_id int,
    verification_result int, verified_at timestamp DEFAULT now());
CREATE TABLE evaluation (id serial PRIMARY KEY, species_id int, model_id int,
    precision_score real, precision_lower_ci real, precision_upper_ci real, total_samples int,
    calculation_version int, calculated_by_user_id int, is_current boolean,
    calculated_at timestamp DEFAULT now(), logistic_beta0 real, logistic_beta1 real,
    logistic_r_squared real, logistic_n_samples int, logistic_status text,
    logistic_calculated_at timestamp,
    p0_9_threshold real, p0_9_lower_ci real, p0_9_upper_ci real,
    p0_95_threshold real, p0_95_lower_ci real, p0_95_upper_ci real,
    p0_99_threshold real, p0_99_lower_ci real, p0_99_upper_ci real);
INSERT INTO species (scientific_name) VALUES ('Strix aluco'), ('Bubo bubo');
"""
OLD, NEW = datetime(2026, 11, 1), datetime(2026, 12, 1)
CUTOFF = datetime(2026, 11, 15, 17, 37, 53)


@pytest.fixture(scope='module')
def pg_engine():
    pgserver = pytest.importorskip('pgserver')
    root = tempfile.mkdtemp(prefix='pamsel_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    yield engine
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def pg(pg_engine):
    """Species 1: 12 old segments all confirmed, 12 new all rejected. Species 2: new only."""
    with pg_engine.begin() as c:
        c.exec_driver_sql('DROP SCHEMA public CASCADE; CREATE SCHEMA public;' + SCHEMA)
        for species, when, verdict in ((1, OLD, 1), (1, NEW, 0), (2, NEW, 0)):
            for i in range(12):
                sid = c.execute(text(
                    'INSERT INTO segments (species_id, model_id, confidence_level, upload_date) '
                    'VALUES (:s, 1, :c, :d) RETURNING id'),
                    {'s': species, 'c': 0.5 + i / 30, 'd': when}).scalar()
                c.execute(text('INSERT INTO segment_verifications (segment_id, user_id, '
                               'verification_result) VALUES (:i, 1, :v), (:i, 2, :v)'),
                          {'i': sid, 'v': verdict})
    return pg_engine


@pytest.mark.integration
def test_backfill_by_date_is_idempotent_and_keeps_known_methods(pg):
    from scripts.init_pam_segment_selection import apply, plan
    with pg.connect() as c:
        assert plan(c, CUTOFF) == {'random': (12, 12), 'priority': (24, 24)}
    assert apply(pg, CUTOFF) == 36
    with pg.begin() as c:
        c.exec_driver_sql("INSERT INTO segments (species_id, upload_date, selection_method) "
                          "VALUES (1, '2026-12-20', 'random')")
        c.exec_driver_sql("INSERT INTO species (scientific_name) VALUES ('Asio otus')")
    assert apply(pg, CUTOFF) == 0
    with pg.connect() as c:
        assert dict(c.exec_driver_sql('SELECT selection_method, count(*) FROM segments '
                                      'GROUP BY 1').fetchall()) == {'random': 13, 'priority': 24}
        assert [tuple(map(float, r)) for r in c.exec_driver_sql(
            'SELECT audio_min_confidence, audio_verify_percent FROM species')] == [(0.9, 1.0)] * 3


@pytest.mark.integration
def test_metrics_use_random_segments_only(pg, app):
    from app.pam import pam_evaluation_utils as ev
    from scripts.init_pam_segment_selection import apply
    apply(pg, CUTOFF)
    with patch.object(ev, 'get_pam_db_connection', side_effect=pg.connect), app.app_context():
        assert ev.recalculate_all_metrics(1)['success']
        # All 24 would give 0.5; the 12 random ones were all confirmed.
        with pg.connect() as c:
            assert c.exec_driver_sql('SELECT species_id, precision_score, total_samples '
                                     'FROM evaluation').fetchall() == [(1, 1.0, 12)]
        assert ev.calculate_logistic_regression(1, 1)['n_samples'] == 12
        assert len(ev.get_species_logistic_data(1, model_id=1)['points']) == 12
        assert [(r.species_id, r.verified_segments)
                for r in ev.get_species_for_dropdown(model_id=1)] == [(1, 12)]
        only_priority = ev.recalculate_all_metrics(1, target_species_id=2)
        assert not only_priority['success']
        assert only_priority['diagnostic']['verified_segments'] == 0


@pytest.mark.integration
def test_registration_and_zip_upload_store_the_method(pg, app):
    from app.pam import pam_upload_utils as up
    from app.pam.pam_segment_sampling import register_sampled_segment
    from scripts.init_pam_segment_selection import apply
    apply(pg, CUTOFF)
    parsed = {'original_filename': 'z.wav', 'confidence': 0.5, 'location': 'L',
              'date': None, 'time': None}
    with app.app_context(), pg.begin() as c:
        register_sampled_segment(
            c, species_id=1, detection_id=7, recording_id=7, segment_filename='p.flac',
            confidence=0.95, location_name='L', recorded_date=None, recorded_time=None,
            file_path='/x', model_id=1, selection_method='priority')
        up.save_segment_to_db(parsed, 1, '/z', c)
        up.save_segment_with_verification({**parsed, 'original_filename': 'v.wav'}, 1, '/v', c, 1)
        got = dict(c.exec_driver_sql('SELECT filename, selection_method FROM segments '
                                     'WHERE filename IS NOT NULL').fetchall())
    assert got == {'p.flac': 'priority', 'z.wav': 'random', 'v.wav': 'random'}
