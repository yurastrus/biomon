# SPDX-License-Identifier: AGPL-3.0-only
"""Server-side audio, stage 2: the BirdNET worker (BirdNET itself is replaced by a fake)."""
import os
import shutil
import tempfile
from datetime import datetime
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, text

from app.pam import audio_ingest as ai
from app.pam import audio_worker as aw

SCHEMA = """
CREATE TABLE locations (location_id serial PRIMARY KEY, location_name text);
CREATE TABLE species (species_id serial PRIMARY KEY, scientific_name varchar UNIQUE NOT NULL,
    common_name_en varchar, audio_min_confidence numeric(4,3) NOT NULL DEFAULT 0.9);
CREATE TABLE models (model_id int, name text, version text, description text, conf_column text);
CREATE TABLE segments (id serial PRIMARY KEY, species_id int, model_id int, recording_id bigint, detection_id bigint, upload_date timestamp);
CREATE TABLE recordings (recording_id serial PRIMARY KEY, filename varchar UNIQUE NOT NULL,
    location_id int NOT NULL, datetime_start timestamptz, duration_minutes numeric NOT NULL DEFAULT 5);
CREATE TABLE detections (detection_id bigserial PRIMARY KEY, recording_id int NOT NULL,
    species_id int NOT NULL, start_s real NOT NULL, end_s real NOT NULL, confidence real,
    UNIQUE (recording_id, species_id, start_s, end_s));
CREATE TABLE pam_settings (key text PRIMARY KEY, value text, updated_at timestamp, updated_by text);
INSERT INTO locations (location_name) VALUES ('Pond');
INSERT INTO species (scientific_name, common_name_en, audio_min_confidence) VALUES
    ('Parus major', 'Great Tit', 0.9), ('Strix aluco', 'Tawny Owl', 0.5);
"""


@pytest.fixture(scope='module')
def pg_engine():
    pgserver = pytest.importorskip('pgserver')
    root = tempfile.mkdtemp(prefix='pamworker_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    yield engine
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(autouse=True)
def _no_cutting(monkeypatch):
    """Stage 3 (cutting, retention) has its own tests, test_pam_audio_cut.py."""
    from app.pam import audio_cut, audio_retention
    monkeypatch.setattr(aw, 'analyzer_version', lambda app: '3.0.0')
    monkeypatch.setattr(audio_cut, 'cut_pending',
                        lambda app, conn, log=print, rng=None, **kw: {'cut': 0, 'failed': 0, 'files': 0})
    monkeypatch.setattr(audio_retention, 'cleanup',
                        lambda app, conn, log=print: {'deleted': 0, 'freed': 0, 'parts': 0})


@pytest.fixture
def env(app, pg_engine, tmp_path):
    from app.pam import pam_settings
    sql = ''.join(open(os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations', name),
                       encoding='utf-8').read() for name in ('0020_audio_ingest.sql', '0021_audio_no_copy.sql',
                                                     '0022_classifier_versions.sql'))
    with pg_engine.begin() as c:
        c.exec_driver_sql('DROP SCHEMA public CASCADE; CREATE SCHEMA public;' + SCHEMA)
        c.exec_driver_sql(sql.replace('BEGIN;', '').replace('COMMIT;', ''))
    app.config['PAM_AUDIO_PATH'] = str(tmp_path / 'audio')
    pam_settings.forget()
    yield pg_engine
    pam_settings.forget()


def queue(app, engine, n=1, minute0=0):
    """n queued files with real (empty) files in the inbox. Returns their stored names."""
    names = []
    inbox = ai.inbox_dir(app)
    with engine.begin() as c:
        for i in range(n):
            t = datetime(2026, 10, 1, 12, minute0 + 5 * i)
            stored = ai.stored_name_for(1, t)
            open(os.path.join(inbox, stored), 'wb').close()
            ai.enqueue(c, original_name=f'POND_{t:%Y%m%d_%H%M%S}.wav', stored_name=stored,
                       location_id=1, recorded_at=t, duration_s=300, sample_rate=24000,
                       channels=1, size_bytes=1000, user_id=1)
            names.append(stored)
    return names


def fake_runner(rows_by_file, seen=None):
    def runner(app, input_dir, out_dir, floor):
        if seen is not None:
            seen.append((sorted(os.listdir(input_dir)), floor))
        return [(f, s, e, sci, com, conf) for f, rows in rows_by_file.items()
                for (s, e, sci, com, conf) in rows]
    return runner


def run(app, engine, runner, **kw):
    kw.setdefault('use_locks', False)
    kw.setdefault('log', lambda m: None)
    with engine.connect() as conn:
        return aw.run_once(app, conn, runner=runner, **kw)


def state(engine):
    with engine.connect() as c:
        return {
            'uploads': [tuple(r) for r in c.execute(text(
                'SELECT status, detections_stored, detections_below_stored, attempts '
                'FROM audio_uploads ORDER BY id'))],
            'detections': c.execute(text(
                'SELECT s.scientific_name, d.start_s, round(d.confidence::numeric, 2) FROM detections d '
                'JOIN species s USING (species_id) ORDER BY 1, 2')).fetchall(),
            'below': c.execute(text('SELECT count(*) FROM audio_below_threshold_detections')).scalar(),
            'recordings': c.execute(text('SELECT filename, duration_minutes FROM recordings')).fetchall(),
        }


@pytest.mark.integration
def test_threshold_is_per_species_and_a_recording_is_made_even_without_detections(app, env):
    a, b = queue(app, env, 2)
    rows = {a: [(0, 3, 'Parus major', 'Great Tit', 0.95),     # >= 0.9: stored
                (3, 6, 'Parus major', 'Great Tit', 0.60),     # below 0.9
                (6, 9, 'Strix aluco', 'Tawny Owl', 0.60)],    # >= 0.5: stored
            b: []}
    with env.begin() as c:
        c.exec_driver_sql("INSERT INTO pam_settings (key, value) VALUES "
                          "('audio_below_threshold_percent', '0')")
    s = run(app, env, fake_runner(rows))
    assert (s['done'], s['failed'], s['skipped_reason']) == (2, 0, None)
    st = state(env)
    assert st['uploads'] == [('done', 2, 0, 0), ('done', 0, 0, 0)]
    assert [(n, st_, float(c)) for n, st_, c in st['detections']] == [
        ('Parus major', 0.0, 0.95), ('Strix aluco', 6.0, 0.6)]
    assert st['below'] == 0
    assert [r[0] for r in st['recordings']] == ['POND_20261001_120000.wav', 'POND_20261001_120500.wav']
    assert float(st['recordings'][0][1]) == 5.0


@pytest.mark.integration
def test_below_threshold_share_is_kept_in_its_own_table(app, env):
    (a,) = queue(app, env, 1)
    low = [(i * 3, i * 3 + 3, 'Parus major', 'Great Tit', 0.3) for i in range(200)]
    with env.begin() as c:
        c.exec_driver_sql("INSERT INTO pam_settings (key, value) VALUES "
                          "('audio_below_threshold_percent', '100')")
    run(app, env, fake_runner({a: low}))
    st = state(env)
    assert st['below'] == 200 and st['detections'] == []
    assert st['uploads'] == [('done', 0, 200, 0)]

    # a share: the draw is fixed per detection, so re-running selects the same ones
    with env.begin() as c:
        c.exec_driver_sql("DELETE FROM audio_below_threshold_detections; "
                          "UPDATE audio_uploads SET status = 'queued'; "
                          "UPDATE pam_settings SET value = '10'")
    from app.pam import pam_settings
    pam_settings.forget()
    run(app, env, fake_runner({a: low}))
    first = state(env)['below']
    assert 5 <= first <= 40
    with env.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET status = 'queued'")
    run(app, env, fake_runner({a: low}))
    assert state(env)['below'] == first


@pytest.mark.integration
def test_new_species_are_added_with_the_default_threshold(app, env):
    (a,) = queue(app, env, 1)
    run(app, env, fake_runner({a: [(0, 3, 'Tringa stagnatilis', 'Marsh Sandpiper', 0.97),
                                   (3, 6, 'Tringa stagnatilis', 'Marsh Sandpiper', 0.5)]}))
    with env.connect() as c:
        name, thr = c.execute(text("SELECT common_name_en, audio_min_confidence FROM species "
                                   "WHERE scientific_name = 'Tringa stagnatilis'")).one()
    assert (name, float(thr)) == ('Marsh Sandpiper', 0.9)
    assert [r[0] for r in state(env)['detections']] == ['Tringa stagnatilis']


@pytest.mark.integration
def test_confidence_floor_follows_sampling(app, env):
    queue(app, env, 1)
    seen = []
    run(app, env, fake_runner({}, seen))
    assert seen[0][1] == 0.1                                  # sampling on by default (1 %)
    queue(app, env, 1, minute0=30)
    with env.begin() as c:
        c.exec_driver_sql("INSERT INTO pam_settings (key, value) VALUES "
                          "('audio_below_threshold_percent', '0')")
    from app.pam import pam_settings
    pam_settings.forget()
    seen.clear()
    run(app, env, fake_runner({}, seen))
    assert seen[0][1] == 0.5                                  # sampling off: the lowest species threshold


@pytest.mark.integration
def test_files_are_taken_in_batches_and_bad_batch_falls_back_to_single_files(app, env):
    names = queue(app, env, 3)
    calls = []

    def runner(app_, input_dir, out_dir, floor):
        files = sorted(os.listdir(input_dir))
        calls.append(files)
        if names[1] in files:
            raise aw.BirdnetFailed('corrupt file')
        return []
    s = run(app, env, runner)
    assert (s['done'], s['failed']) == (2, 1)
    st = state(env)
    assert [u[0] for u in st['uploads']] == ['done', 'queued', 'done']       # bad file is retried later
    assert st['uploads'][1][3] == 1                                          # one attempt counted
    assert calls[0] == sorted(names) and len(calls) == 4


@pytest.mark.integration
def test_a_file_fails_for_good_after_three_attempts(app, env):
    queue(app, env, 1)

    def runner(*_a):
        raise aw.BirdnetFailed('boom')
    for _ in range(3):
        run(app, env, runner)
    with env.connect() as c:
        assert c.execute(text('SELECT status, attempts, error FROM audio_uploads')).one() == ('failed', 3, 'boom')
    assert run(app, env, runner)['done'] == 0                                # nothing left to take


@pytest.mark.integration
def test_missing_file_is_failed_not_crashed(app, env):
    (a,) = queue(app, env, 1)
    os.remove(os.path.join(ai.inbox_dir(app), a))
    s = run(app, env, fake_runner({}))
    assert s['done'] == 0
    with env.connect() as c:
        assert 'missing' in c.execute(text('SELECT error FROM audio_uploads')).scalar()


@pytest.mark.integration
def test_stale_processing_rows_return_to_the_queue(app, env):
    queue(app, env, 1)
    with env.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET status = 'processing', "
                          "started_at = now() - interval '5 hours'")
    assert run(app, env, fake_runner({}))['done'] == 1


@pytest.mark.integration
def test_max_files_limits_the_run(app, env):
    queue(app, env, 5)
    s = run(app, env, fake_runner({}), max_files=2)
    assert s['done'] == 2
    assert [u[0] for u in state(env)['uploads']] == ['done', 'done', 'queued', 'queued', 'queued']


def test_combined_table_parsing(tmp_path):
    p = tmp_path / 'BirdNET_CombinedTable.csv'
    p.write_text('Start (s),End (s),Scientific name,Common name,Confidence,File\n'
                 '3.0,6.0,Parus major,Great Tit,0.95,/x/y/1_20261001_120000.flac\n'
                 'bad,row\n'
                 '9.0,12.0,Strix aluco,Tawny Owl,0.51,C:\\z\\1_20261001_120500.flac\n', encoding='utf-8')
    assert aw.parse_combined_csv(p) == [
        ('1_20261001_120000.flac', 3.0, 6.0, 'Parus major', 'Great Tit', 0.95),
        ('1_20261001_120500.flac', 9.0, 12.0, 'Strix aluco', 'Tawny Owl', 0.51)]


@pytest.mark.skipif(aw.fcntl is None, reason='needs fcntl (Linux)')
def test_second_worker_and_deepfaune_make_the_run_wait(app, tmp_path):
    import fcntl
    app.config['PAM_AUDIO_PATH'] = str(tmp_path / 'audio')
    app.config['PAM_DEEPFAUNE_LOCK'] = str(tmp_path / 'df.lock')
    held = open(tmp_path / 'df.lock', 'a+')
    fcntl.flock(held, fcntl.LOCK_EX)
    try:
        class NoDb:
            def execute(self, *a, **k):
                raise AssertionError('must not touch the queue while DeepFaune runs')

            def commit(self):
                pass
        with patch.object(aw, 'release_stale', return_value=0), patch.object(aw, 'claim_batch') as claim:
            s = aw.run_once(app, NoDb(), use_locks=True, log=lambda m: None)
        assert s['skipped_reason'] == 'DeepFaune is running' and not claim.called
    finally:
        held.close()


def test_species_list_ships_with_the_module():
    lines = [l for l in open(aw.SPECIES_LIST, encoding='utf-8').read().splitlines() if l]
    assert len(lines) == 493 and all('_' in l for l in lines)
    assert len({l.split('_')[0] for l in lines}) == 493


# ── classifier versions, frogs and seasons (migration 0022) ──────────────────

def detections(engine):
    """{(file, species, start): (score, classifier)}"""
    with engine.connect() as c:
        return {(f, n, s): (round(float(v), 2), k) for f, n, s, v, k in c.execute(text(
            "SELECT r.filename, s.scientific_name, d.start_s, d.confidence, "
            "trim(concat_ws(' ', c.name, c.model_version, c.analyzer_version)) FROM detections d "
            "JOIN recordings r USING (recording_id) JOIN species s USING (species_id) "
            "LEFT JOIN classifiers c ON c.classifier_id = d.classifier_id"))}


def imported(engine, name, rows, version=None, **kw):
    """Import a BirdNET CSV with [(species, start, score)]; version = (model, analyzer) columns."""
    from app.pam.pam_import_utils import BirdNETImporter, PAMImportProcessor
    head, cells = (',model,analyzer_version', ',' + ','.join(version)) if version else ('', '')
    body = ''.join(f'{a},{a + 3},{sci},x,{v},"/mnt/f/a, b/{name}"{cells}\n' for sci, a, v in rows)

    class Upload:
        def read(self):
            return f'Start (s),End (s),Scientific name,Common name,Confidence,File{head}\n{body}'.encode()
    return PAMImportProcessor(engine, 1, BirdNETImporter(), model_id=1, conf_column='confidence',
                              **kw).process_batch([Upload()])


NEW = ('BirdNET 3.0', '3.0.0')


@pytest.mark.integration
def test_newer_release_updates_matches_adds_new_and_keeps_the_rest(app, env):
    imported(env, 'A_20260501_050000.wav', [('Parus major', 0, .9), ('Strix aluco', 3, .8)])
    with env.begin() as c:
        before = c.execute(text("SELECT detection_id FROM detections ORDER BY start_s")).scalars().all()
    # the archive is FLAC now, and BirdNET 3.0 calls the wren otherwise
    st = imported(env, 'A_20260501_050000.flac',
                  [('Parus major', 0, .6), ('Nannus troglodytes', 6, .7)], NEW)
    assert (st['recordings_new'], st['recordings_existing']) == (0, 1)
    assert (st['detections_inserted'], st['detections_duplicate'], st['detections_kept_newer']) == (1, 1, 0)
    f = 'A_20260501_050000.wav'
    assert detections(env) == {(f, 'Parus major', 0): (.6, 'BirdNET 3.0 3.0.0'),
                               (f, 'Troglodytes troglodytes', 6): (.7, 'BirdNET 3.0 3.0.0'),
                               (f, 'Strix aluco', 3): (.8, 'BirdNET 2.4')}
    with env.connect() as c:
        assert c.execute(text("SELECT detection_id FROM detections WHERE start_s < 6 ORDER BY start_s")
                         ).scalars().all() == before               # same rows: verification stays
        assert [(r[0], r[1], round(r[2], 2)) for r in c.execute(text(
            'SELECT * FROM detection_score_history'))] == [(before[0], 1, .9)]
        assert c.execute(text('SELECT classifier_id FROM recordings')).scalars().all() == [3]


@pytest.mark.integration
def test_import_by_species_thresholds_reads_the_table_and_gives_a_new_species_the_default(app, env):
    with env.begin() as c:
        c.execute(text("INSERT INTO species (scientific_name, audio_min_confidence) VALUES ('Hyla orientalis', 0.1) "
                       "ON CONFLICT (scientific_name) DO UPDATE SET audio_min_confidence = 0.1"))
        # out of season on the day of the recording: the import must not care
        c.execute(text("UPDATE species SET audio_season_from = '02-15', audio_season_to = '06-30' "
                       "WHERE scientific_name = 'Hyla orientalis'"))
    st = imported(env, 'A_20261001_050000.wav',
                  [('Hyla orientalis', 0, .1), ('Hyla orientalis', 3, .09), ('Avis nova', 6, .9), ('Avis nova', 9, .89)],
                  threshold_mode='species')
    assert (st['detections_inserted'], st['detections_filtered']) == (2, 2)
    f = 'A_20261001_050000.wav'
    assert set(detections(env)) == {(f, 'Hyla orientalis', 0), (f, 'Avis nova', 6)}


@pytest.mark.integration
def test_older_release_never_replaces_a_newer_score(app, env):
    imported(env, 'A_20260501_050000.flac', [('Parus major', 0, .6)], NEW)
    st = imported(env, 'A_20260501_050000.wav', [('Parus major', 0, .9), ('Strix aluco', 3, .8)])
    assert (st['detections_inserted'], st['detections_kept_newer']) == (1, 1)
    assert detections(env)[('A_20260501_050000.flac', 'Parus major', 0)] == (.6, 'BirdNET 3.0 3.0.0')
    with env.connect() as c:
        assert c.execute(text('SELECT classifier_id FROM recordings')).scalar() == 3


@pytest.mark.integration
def test_a_future_release_needs_no_change_and_versions_compare_as_numbers(app, env):
    imported(env, 'A_20260501_050000.flac', [('Parus major', 0, .6)], ('BirdNET 3.9', '3.0.0'))
    imported(env, 'A_20260501_050000.flac', [('Parus major', 0, .7)], ('BirdNET 3.10', '4.0.0'))
    imported(env, 'A_20260501_050000.flac', [('Parus major', 0, .8)], NEW)
    assert list(detections(env).values()) == [(.7, 'BirdNET 3.10 4.0.0')]


@pytest.mark.integration
def test_version_chosen_in_the_form_is_used_only_without_columns(app, env):
    chosen = ('BirdNET', '2.4', '3.0.0')
    imported(env, 'A_20260501_050000.flac', [('Parus major', 0, .6)], classifier=chosen)
    imported(env, 'B_20260501_050000.flac', [('Parus major', 0, .6)], NEW, classifier=chosen)
    assert sorted(v[1] for v in detections(env).values()) == ['BirdNET 2.4 3.0.0', 'BirdNET 3.0 3.0.0']


@pytest.mark.integration
def test_a_frognet_file_keeps_its_name_when_the_page_default_is_birdnet_3(app, env):
    imported(env, 'A_20260501_050000.flac', [('Hyla orientalis', 0, .95)], ('FrogNET_v.3_26052025', '3.0.0'),
             classifier=aw.cv.IMPORT_DEFAULT)
    assert [v[1] for v in detections(env).values()] == ['FrogNET 3 3.0.0']


@pytest.fixture
def frogs(app, tmp_path):
    folder = tmp_path / 'FrogNET_v.3'
    folder.mkdir()
    (folder / 'frog_net.tflite').write_bytes(b'x')
    (folder / 'frog_net_Labels.txt').write_text('Rana arvalis_Moor Frog\nRana dalmatina_Agile Frog\n')
    app.config['PAM_FROGNET_MODEL'] = str(folder / 'frog_net.tflite')
    yield
    app.config['PAM_FROGNET_MODEL'] = None


def queue_on(app, engine, *days):
    names = []
    for d in days:
        stored = ai.stored_name_for(1, d)
        open(os.path.join(ai.inbox_dir(app), stored), 'wb').close()
        with engine.begin() as c:
            ai.enqueue(c, original_name=f'POND_{d:%Y%m%d_%H%M%S}.flac', stored_name=stored, location_id=1,
                       recorded_at=d, duration_s=300, sample_rate=24000, channels=1, size_bytes=1, user_id=1)
        names.append(stored)
    return names


@pytest.mark.integration
def test_frogs_are_sought_only_in_their_season_each_with_its_threshold(app, env, frogs):
    winter, april, may = queue_on(app, env, datetime(2026, 2, 14, 12), datetime(2026, 4, 1, 12),
                                  datetime(2026, 5, 20, 12))
    with env.begin() as c:                      # one species gets its own dates
        c.exec_driver_sql("UPDATE species SET audio_season_to = '04-30' WHERE scientific_name = 'Rana arvalis'")
        c.exec_driver_sql("INSERT INTO pam_settings (key, value) VALUES ('audio_below_threshold_percent', '0')")
    seen = []
    croaks = [(0, 3, 'Rana arvalis', 'Moor Frog', .6), (3, 6, 'Rana dalmatina', 'Agile Frog', .98),
              (6, 9, 'Rana dalmatina', 'Agile Frog', .995)]
    s = run(app, env, fake_runner({april: [(0, 3, 'Parus major', 'Great Tit', .95)]}),
            frog_runner=fake_runner({april: croaks, may: croaks}, seen))
    assert (s['done'], s['failed']) == (3, 0)
    assert seen == [(sorted([april, may]), 0.5)]
    label = 'FrogNET 3 3.0.0'
    assert detections(env) == {
        ('POND_20260401_120000.flac', 'Parus major', 0): (.95, 'BirdNET 3.0 3.0.0'),
        ('POND_20260401_120000.flac', 'Rana arvalis', 0): (.6, label),
        ('POND_20260401_120000.flac', 'Rana dalmatina', 6): (.99 if round(.995, 2) == .99 else 1.0, label),
        ('POND_20260520_120000.flac', 'Rana dalmatina', 6): (.99 if round(.995, 2) == .99 else 1.0, label)}


@pytest.mark.parametrize('label, parsed', [
    ('BirdNET 3.0', ('BirdNET', '3.0')), ('FrogNET_v.3_26052025', ('FrogNET', '3')), ('FrogNET_3', ('FrogNET', '3')),
    ('MyModel', ('MyModel', '')), ('', ('', ''))])
def test_model_names_are_split_into_name_and_version(label, parsed):
    from app.pam.classifier_versions import parse_model
    assert parse_model(label) == parsed


def test_season_can_run_over_new_year():
    day = lambda m, d: datetime(2026, m, d).date()
    assert aw.in_season(day(2, 15), ('02-15', '06-30')) and aw.in_season(day(6, 30), ('02-15', '06-30'))
    assert not aw.in_season(day(7, 1), ('02-15', '06-30'))
    assert aw.in_season(day(1, 5), ('11-01', '02-28')) and not aw.in_season(day(5, 5), ('11-01', '02-28'))


def test_species_list_gets_the_names_of_birdnet_3(tmp_path):
    aw.write_species_list(aw.SPECIES_LIST, tmp_path / 'l.txt')
    lines = (tmp_path / 'l.txt').read_text(encoding='utf-8').splitlines()
    assert len(lines) == 493 and 'Nannus troglodytes_Eurasian Wren' in lines and 'Astur gentilis_Eurasian Goshawk' in lines
    assert not any(l.startswith('Troglodytes') for l in lines)


@pytest.mark.integration
def test_migration_labels_what_was_there(app, env):
    queue(app, env, 1)
    run(app, env, fake_runner({}))
    imported(env, 'OLD_20260101_050000.wav', [('Parus major', 0, .9)])
    path = os.path.join(os.path.dirname(aw.__file__), 'migrations', '0022_classifier_versions.sql')
    body = open(path, encoding='utf-8').read().replace('BEGIN;', '').replace('COMMIT;', '')
    with env.begin() as c:
        c.exec_driver_sql("DROP TABLE detection_score_history, classifiers; DROP INDEX uq_recordings_stem; "
                          "ALTER TABLE recordings DROP COLUMN classifier_id; ALTER TABLE segments DROP COLUMN classifier_id; "
                          "ALTER TABLE detections DROP COLUMN classifier_id; "
                          "ALTER TABLE audio_below_threshold_detections DROP COLUMN classifier_id")
        c.exec_driver_sql("UPDATE species SET audio_min_confidence = 0.7 WHERE scientific_name = 'Rana arvalis'")
    for _ in range(2):
        with env.begin() as c:
            c.exec_driver_sql(body)
    with env.connect() as c:
        assert dict(c.execute(text('SELECT filename, classifier_id FROM recordings')).fetchall()) == {
            'POND_20261001_120000.wav': 2, 'OLD_20260101_050000.wav': 1}
        assert c.execute(text('SELECT classifier_id FROM detections')).scalars().all() == [1]
        assert float(c.execute(text("SELECT audio_min_confidence FROM species WHERE scientific_name = 'Rana arvalis'")
                               ).scalar()) == .7          # an admin's change is not undone
