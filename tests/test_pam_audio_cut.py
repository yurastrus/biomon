# SPDX-License-Identifier: AGPL-3.0-only
"""Server-side audio, stage 3: verification segments, retention and early replacement."""
import os
import random
import shutil
import tempfile
from datetime import datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import create_engine, text

from app.pam import audio_cut as ac
from app.pam import audio_ingest as ai
from app.pam import audio_retention as ar
from app.pam import audio_worker as aw
from app.pam import segment_rates

sf = pytest.importorskip('soundfile')

SCHEMA = """
CREATE TABLE locations (location_id serial PRIMARY KEY, location_name text, lat real, lon real);
CREATE TABLE segment_verifications (segment_id int, user_id int, verified_at timestamp DEFAULT now());
CREATE TABLE location_institutions (location_id int, institution_id int);
CREATE TABLE species (species_id serial PRIMARY KEY, scientific_name varchar UNIQUE NOT NULL,
    common_name_en varchar, redbook2021 varchar,
    audio_min_confidence numeric(4,3) NOT NULL DEFAULT 0.9,
    audio_verify_percent numeric(5,2) NOT NULL DEFAULT 1);
CREATE TABLE models (model_id int, name text, version text, description text, conf_column text);
CREATE TABLE recordings (recording_id serial PRIMARY KEY, filename varchar UNIQUE NOT NULL,
    location_id int NOT NULL, datetime_start timestamptz, duration_minutes numeric NOT NULL DEFAULT 5);
CREATE TABLE detections (detection_id bigserial PRIMARY KEY, recording_id int NOT NULL,
    species_id int NOT NULL, start_s real NOT NULL, end_s real NOT NULL, confidence real,
    UNIQUE (recording_id, species_id, start_s, end_s));
CREATE TABLE segments (id serial PRIMARY KEY, species_id int NOT NULL, filename varchar NOT NULL,
    confidence_level double precision NOT NULL, location_name varchar NOT NULL,
    recorded_date date NOT NULL, recorded_time time NOT NULL, file_path varchar NOT NULL,
    upload_date timestamp DEFAULT CURRENT_TIMESTAMP, status varchar DEFAULT 'pending',
    verification_count int DEFAULT 0, positive_verifications int DEFAULT 0, start_s real,
    recording_id bigint, detection_id bigint, model_id int, selection_method varchar(16));
CREATE TABLE pam_settings (key text PRIMARY KEY, value text, updated_at timestamp, updated_by text);
INSERT INTO locations (location_name) VALUES ('POND');
INSERT INTO species (scientific_name, audio_min_confidence, audio_verify_percent) VALUES
    ('Parus major', 0.5, 100), ('Strix aluco', 0.5, 100), ('Turdus merula', 0.5, 0);
"""
RATE = 24000
WHEN = datetime(2026, 10, 1, 12, 0)


@pytest.fixture(scope='module')
def pg_engine():
    pgserver = pytest.importorskip('pgserver')
    root = tempfile.mkdtemp(prefix='pamcut_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    yield engine
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def env(app, pg_engine, tmp_path, monkeypatch):
    monkeypatch.setattr(segment_rates, 'TIME_ZONE', 'EET-2EEST,M3.5.0/3,M10.5.0/4')    # pgserver has no zone files
    from app.pam import pam_settings
    sql = ''.join(open(os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations', name),
                       encoding='utf-8').read() for name in ('0020_audio_ingest.sql', '0021_audio_no_copy.sql',
                                                     '0022_classifier_versions.sql',
                                                     '0023_segment_rates.sql', '0024_segment_window.sql'))
    with pg_engine.begin() as c:
        c.exec_driver_sql('DROP SCHEMA public CASCADE; CREATE SCHEMA public;' + SCHEMA)
        c.exec_driver_sql(sql.replace('BEGIN;', '').replace('COMMIT;', ''))
    app.config['PAM_AUDIO_PATH'] = str(tmp_path / 'audio')
    app.config['PAM_UPLOAD_PATH'] = str(tmp_path / 'segments')
    pam_settings.forget()
    segment_rates._history.clear()
    yield pg_engine
    pam_settings.forget()


def add_done_file(app, engine, minute=0, seconds=60, detections=(), status='done', age_days=0):
    """A classified file: audio in the inbox, recording, detections, queue row."""
    t = WHEN + timedelta(minutes=minute)
    stored = ai.stored_name_for(1, t)
    path = os.path.join(ai.inbox_dir(app), stored)
    sf.write(path, (np.sin(np.arange(RATE * seconds) / 7) * 8000).astype('int16'), RATE,
             format='FLAC', subtype='PCM_16')
    with engine.begin() as c:
        uid = ai.enqueue(c, original_name=f'POND_{t:%Y%m%d_%H%M%S}.wav', stored_name=stored,
                         location_id=1, recorded_at=t, duration_s=seconds, sample_rate=RATE,
                         channels=1, size_bytes=os.path.getsize(path), user_id=1)
        rec = c.execute(text("INSERT INTO recordings (filename, location_id, datetime_start) "
                             "VALUES (:f, 1, :t) RETURNING recording_id"),
                        {'f': f'POND_{t:%Y%m%d_%H%M%S}.wav', 't': t}).scalar()
        for species, start, conf in detections:
            sid = c.execute(text('SELECT species_id FROM species WHERE scientific_name = :n'),
                            {'n': species}).scalar()
            c.execute(text('INSERT INTO detections (recording_id, species_id, start_s, end_s, confidence) '
                           'VALUES (:r, :s, :a, :b, :c)'), {'r': rec, 's': sid, 'a': start, 'b': start + 3, 'c': conf})
        c.execute(text("UPDATE audio_uploads SET status = :s, recording_id = :r, "
                       "finished_at = now() - make_interval(days => :d) WHERE id = :i"),
                  {'s': status, 'r': rec, 'i': uid, 'd': age_days})
    return uid, stored, path


def cut(app, engine, **kw):
    with engine.connect() as conn:
        return ac.cut_pending(app, conn, log=lambda m: None, rng=random.Random(1), **kw)


def segments(engine):
    with engine.connect() as c:
        return [dict(r._mapping) for r in c.execute(text(
            'SELECT sg.*, s.scientific_name FROM segments sg JOIN species s USING (species_id) ORDER BY sg.id'))]


@pytest.mark.integration
def test_drawn_detections_are_registered_and_files_are_cut_losslessly(app, env):
    uid, stored, path = add_done_file(app, env, detections=[
        ('Parus major', 5, 0.95), ('Parus major', 20, 0.9), ('Strix aluco', 30, 0.8),
        ('Turdus merula', 40, 0.99),          # species switched off (0 %)
        ('Parus major', 50, 0.3)])            # below the species threshold: not a candidate
    s = cut(app, env)
    assert s == {'cut': 3, 'failed': 0, 'files': 1}   # fixed 100 % for both species
    rows = segments(env)
    assert {r['scientific_name'] for r in rows} == {'Parus major', 'Strix aluco'}
    assert all(r['selection_method'] == 'random' and r['selection_probability'] == 1 and r['status'] == 'pending' and r['model_id'] == 1
               for r in rows)
    assert all(r['file_path'].startswith(app.config['PAM_UPLOAD_PATH']) for r in rows)
    parus = next(r for r in rows if r['scientific_name'] == 'Parus major')
    assert parus['filename'].endswith('_part1.flac') and '_sec' in parus['filename']
    data, rate = sf.read(parus['file_path'], dtype='int16')
    start = int(parus['filename'].split('_sec')[1].split('_')[0])    # the detection's second
    assert start == 5                                                 # drawn rows are numbered in time order
    source, _ = sf.read(path, dtype='int16')
    assert rate == RATE and len(data) == 9 * RATE and parus['window_start_s'] == 3    # 3 s before + detection + 3 s after
    assert np.array_equal(data, source[(start - 3) * RATE:(start + 6) * RATE])    # lossless slice
    with env.connect() as c:
        assert c.execute(text('SELECT cut_at IS NOT NULL, segments_cut FROM audio_uploads')).one() == (True, 3)


@pytest.mark.parametrize('start, expected', [
    (0, (0, 6, 0)), (1.5, (0, 7.5, 1.5)), (3, (0, 9, 3)), (120, (117, 9, 3)), (None, (0, 6, 0))])
def test_clip_window(start, expected):
    """At the start of a recording there is less before the detection, still 3 s after it."""
    assert ac.clip_window(start) == expected


@pytest.mark.integration
def test_portion_is_cut_while_the_queue_is_still_full(app, env):
    """A stream: a classified file leaves without waiting for the others."""
    done, _, _ = add_done_file(app, env, detections=[('Parus major', 5, 0.9)])
    add_done_file(app, env, minute=5, status='queued', detections=[('Parus major', 5, 0.9)])
    assert cut(app, env) == {'cut': 1, 'failed': 0, 'files': 1}
    with env.connect() as c:
        assert c.execute(text('SELECT id FROM audio_uploads WHERE cut_at IS NOT NULL')).scalars().all() == [done]


@pytest.mark.integration
def test_automatic_threshold_follows_the_settings(app, env):
    from app.pam import pam_settings
    with env.begin() as c:
        c.exec_driver_sql("UPDATE species SET audio_verify_percent = NULL")
        c.exec_driver_sql("INSERT INTO pam_settings (key, value) VALUES ('auto_segment_budget_min', '2'), "
                          "('auto_segment_min_hours', '1')")
    pam_settings.forget()
    add_done_file(app, env, detections=[('Parus major', i / 2, 0.9) for i in range(100)])
    s = cut(app, env)
    assert s['files'] == 1 and s['cut'] <= 6                   # budget 2, at most three shares
    with env.connect() as conn:
        rates = segment_rates.place(conn, 1, 10)
    assert rates['budget'] == 2 and rates['cut_recently'] == s['cut']
    probabilities = {round(r['selection_probability'], 4) for r in segments(env)}
    assert probabilities <= {0.02}                             # 2 of 100


@pytest.mark.integration
def test_second_run_does_nothing_and_never_duplicates(app, env):
    add_done_file(app, env, detections=[('Parus major', 5, 0.9)])
    assert cut(app, env)['cut'] == 1
    assert cut(app, env) == {'cut': 0, 'failed': 0, 'files': 0}
    assert len(segments(env)) == 1


@pytest.mark.integration
def test_window_past_the_end_is_shorter_and_total_failure_keeps_the_audio(app, env):
    add_done_file(app, env, seconds=30, detections=[('Parus major', 27, 0.9)])
    assert cut(app, env)['cut'] == 1
    data, rate = sf.read(segments(env)[0]['file_path'])
    assert len(data) == 6 * RATE                      # 3 s before + the detection, nothing after it
    assert segments(env)[0]['window_start_s'] == 3
    _uid, _stored, path = add_done_file(app, env, minute=10, seconds=10,
                                        detections=[('Strix aluco', 500, 0.9)])
    s = cut(app, env)
    assert s['failed'] == 1 and s['files'] == 0
    with env.connect() as c:
        assert c.execute(text('SELECT cut_at FROM audio_uploads WHERE stored_name = :s'),
                         {'s': os.path.basename(path)}).scalar() is None


@pytest.mark.integration
def test_unclassified_files_are_not_cut(app, env):
    add_done_file(app, env, status='queued', detections=[('Parus major', 5, 0.9)])
    assert cut(app, env) == {'cut': 0, 'failed': 0, 'files': 0}


# ── retention ────────────────────────────────────────────────────────────────

def _state(engine, uid):
    with engine.connect() as c:
        return c.execute(text('SELECT deleted_at IS NOT NULL FROM audio_uploads WHERE id = :i'),
                         {'i': uid}).scalar()


@pytest.mark.integration
def test_retention_rules(app, env):
    young, _, p_young = add_done_file(app, env, minute=0)
    old, _, p_old = add_done_file(app, env, minute=5, age_days=15)
    synced, _, p_synced = add_done_file(app, env, minute=10)
    old_uncut, _, p_uncut = add_done_file(app, env, minute=15, age_days=30)
    with env.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET cut_at = now() WHERE id <> %d" % old_uncut)
        c.exec_driver_sql("UPDATE audio_uploads SET synced_at = now() WHERE id = %d" % synced)
    with env.connect() as conn:
        r = ar.cleanup(app, conn, log=lambda m: None)
    assert r['deleted'] == 2
    assert not os.path.exists(p_old) and not os.path.exists(p_synced)
    assert os.path.exists(p_young) and os.path.exists(p_uncut)        # young; and not cut yet
    assert [_state(env, i) for i in (young, old, synced, old_uncut)] == [False, True, True, False]


@pytest.mark.integration
def test_keep_days_is_a_setting(app, env):
    from app.pam import pam_settings
    uid, _, path = add_done_file(app, env, age_days=5)
    with env.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET cut_at = now()")
        c.exec_driver_sql("INSERT INTO pam_settings (key, value) VALUES ('audio_keep_days', '3')")
    pam_settings.forget()
    with env.connect() as conn:
        assert ar.cleanup(app, conn, log=lambda m: None)['deleted'] == 1


@pytest.mark.integration
def test_stale_part_files_are_removed(app, env):
    part = os.path.join(ai.inbox_dir(app), 'x.flac.abc.part')
    fresh = os.path.join(ai.inbox_dir(app), 'y.flac.def.part')
    for p in (part, fresh):
        open(p, 'wb').close()
    old = datetime.now().timestamp() - 2 * 86400
    os.utime(part, (old, old))
    with env.connect() as conn:
        assert ar.cleanup(app, conn, log=lambda m: None)['parts'] == 1
    assert not os.path.exists(part) and os.path.exists(fresh)


@pytest.mark.integration
def test_early_replacement_takes_the_oldest_classified_and_cut_files_first(app, env):
    a, _, pa = add_done_file(app, env, minute=0, age_days=3)
    b, _, pb = add_done_file(app, env, minute=5, age_days=2)
    c_, _, pc = add_done_file(app, env, minute=10, age_days=1)
    d, _, pd = add_done_file(app, env, minute=15, age_days=9)         # oldest, but not cut
    with env.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET cut_at = now() WHERE id <> %d" % d)
    size = os.path.getsize(pa)
    with env.connect() as conn:
        freed = ar.reclaim(app, conn, size + 1)                        # needs more than one file
    assert freed >= 2 * size - 10
    assert not os.path.exists(pa) and not os.path.exists(pb)
    assert os.path.exists(pc) and os.path.exists(pd)


@pytest.mark.integration
def test_ensure_room_replaces_files_before_refusing(app, env, monkeypatch):
    """No room -> the oldest cut file goes, then the upload fits."""
    uid, _, path = add_done_file(app, env, age_days=2)
    with env.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET cut_at = now()")
    calls = iter([2 * ai.GB, 50 * ai.GB])                              # free space before / after the replacement
    monkeypatch.setattr(ai, 'free_bytes', lambda p: next(calls))
    with env.connect() as conn:
        ai.ensure_room(app, conn, 1000)                                # must not raise
    assert not os.path.exists(path)


# ── the whole worker run ─────────────────────────────────────────────────────

@pytest.mark.integration
def test_worker_run_classifies_cuts_and_reports(app, env, monkeypatch):
    monkeypatch.setattr(aw, 'analyzer_version', lambda app: '3.0.0')
    t = datetime(2026, 10, 1, 9, 0)
    stored = ai.stored_name_for(1, t)
    sf.write(os.path.join(ai.inbox_dir(app), stored), np.zeros(RATE * 30, dtype='int16'), RATE,
             format='FLAC', subtype='PCM_16')
    with env.begin() as c:
        ai.enqueue(c, original_name=f'POND_{t:%Y%m%d_%H%M%S}.wav', stored_name=stored, location_id=1,
                   recorded_at=t, duration_s=30, sample_rate=RATE, channels=1, size_bytes=1, user_id=1)

    def runner(app_, in_dir, out_dir, floor):
        return [(stored, 3.0, 6.0, 'Parus major', 'Great Tit', 0.97)]
    with env.connect() as conn:
        s = aw.run_once(app, conn, runner=runner, use_locks=False, log=lambda m: None)
    assert (s['done'], s['failed']) == (1, 0)
    assert s['cut'] == {'cut': 1, 'failed': 0, 'files': 1}
    assert s['retention']['deleted'] == 0
    assert [r['scientific_name'] for r in segments(env)] == ['Parus major']
    with env.connect() as c:                                  # the segment says whose score it carries
        assert c.execute(text('SELECT classifier_id FROM segments')).scalars().all() == [3]


@pytest.mark.integration
def test_one_bad_clip_does_not_pile_up_segments(app, env):
    """The file is closed with a note; a retry would draw a new quota every run."""
    add_done_file(app, env, seconds=30, detections=[('Parus major', 5, 0.9), ('Strix aluco', 500, 0.9)])
    s = cut(app, env)
    assert (s['cut'], s['failed'], s['files']) == (1, 1, 1)
    assert cut(app, env) == {'cut': 0, 'failed': 0, 'files': 0}
    with env.connect() as c:
        assert 'not cut' in c.execute(text('SELECT error FROM audio_uploads')).scalar()


@pytest.mark.integration
def test_existing_segment_file_is_never_overwritten(app, env):
    add_done_file(app, env, detections=[('Parus major', 5, 0.9)])
    with env.connect() as conn:
        (key, files), = ac.waiting_files(conn)
        drawn = ac.plan(conn, *key, [f[0] for f in files], random.Random(1))
        name = drawn[files[0][1]][0][0]['segment_filename']
    folder = os.path.join(app.config['PAM_UPLOAD_PATH'], 'Parus major')
    os.makedirs(folder)
    with open(os.path.join(folder, name), 'wb') as f:
        f.write(b'mine')
    assert cut(app, env)['cut'] == 0
    with open(os.path.join(folder, name), 'rb') as f:
        assert f.read() == b'mine'
