# SPDX-License-Identifier: AGPL-3.0-only
"""Server-side audio, stage 1: FLAC checks, free-space rule, upload queue routes."""
import os
import shutil
import struct
import tempfile
from datetime import datetime
from unittest.mock import patch
from urllib.parse import quote

import pytest
from sqlalchemy import create_engine, text

from app.pam import audio_ingest as ai


def make_flac(path, rate=24000, channels=1, bits=16, seconds=10.0, junk=2000):
    """A file with a valid STREAMINFO block (enough for the checks, not decodable)."""
    total = int(rate * seconds)
    packed = (rate << 44) | ((channels - 1) << 41) | ((bits - 1) << 36) | total
    info = struct.pack('>HH', 4096, 4096) + b'\0' * 6 + packed.to_bytes(8, 'big') + b'\0' * 16
    with open(path, 'wb') as f:
        f.write(b'fLaC' + bytes([0x80]) + (34).to_bytes(3, 'big') + info + b'\xff' * junk)
    return os.path.getsize(path)


# ── pure rules ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize('name,expected', [
    ('ZNESINNYA-2_20261123_163702.wav', datetime(2026, 11, 23, 16, 37, 2)),
    ('242A26056488CE5D_20261007_153000T.WAV', datetime(2026, 10, 7, 15, 30)),
    ('a/b\\X_20260101_000000.flac', datetime(2026, 1, 1)),
    ('no_date.wav', None), ('X_20261340_000000.wav', None), ('', None), (None, None),
])
def test_parse_recorded_at(name, expected):
    assert ai.parse_recorded_at(name) == expected


def test_stored_name():
    assert ai.stored_name_for(7, datetime(2026, 1, 2, 3, 4, 5)) == '7_20260102_030405.flac'


def test_read_flac_info_and_checks(tmp_path):
    p = tmp_path / 'a.flac'
    size = make_flac(p, rate=24000, channels=2, bits=24, seconds=300)
    assert ai.read_flac_info(p) == (24000, 2, 24, 7200000)
    assert ai.check_flac(p, size) == (24000, 2, 300.0)


def test_ultrasound_is_rejected(tmp_path):
    p = tmp_path / 'u.flac'
    size = make_flac(p, rate=192000)
    with pytest.raises(ai.Rejected) as e:
        ai.check_flac(p, size)
    assert e.value.code == 422


@pytest.mark.parametrize('payload', [b'RIFFxxxxWAVE' + b'\0' * 100, b'', b'fLaC'])
def test_not_a_flac_is_rejected(tmp_path, payload):
    p = tmp_path / 'x.flac'
    p.write_bytes(payload)
    with pytest.raises(ai.Rejected):
        ai.read_flac_info(p)


def test_too_large_and_unknown_length(tmp_path):
    p = tmp_path / 'a.flac'
    make_flac(p)
    with pytest.raises(ai.Rejected) as e:
        ai.check_flac(p, ai.MAX_FILE_BYTES + 1)
    assert e.value.code == 413
    make_flac(p, seconds=0)
    with pytest.raises(ai.Rejected):
        ai.check_flac(p, 100)


# ── database and routes ──────────────────────────────────────────────────────

SCHEMA = """
CREATE TABLE locations (location_id serial PRIMARY KEY, location_name text);
CREATE TABLE recordings (recording_id serial PRIMARY KEY, filename varchar UNIQUE NOT NULL,
    location_id int NOT NULL, datetime_start timestamptz, duration_minutes numeric DEFAULT 5);
CREATE TABLE pam_settings (key text PRIMARY KEY, value text, updated_at timestamp, updated_by text);
INSERT INTO locations (location_name) VALUES ('Pond'), ('Forest');
"""


@pytest.fixture(scope='module')
def pg_engine():
    pgserver = pytest.importorskip('pgserver')
    root = tempfile.mkdtemp(prefix='pamaudio_')
    srv = pgserver.get_server(root, cleanup_mode='stop')
    engine = create_engine(srv.get_uri())
    yield engine
    engine.dispose()
    srv.cleanup()
    shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def pg(pg_engine):
    sql = open(os.path.join(os.path.dirname(__file__), '..', 'app', 'pam', 'migrations',
                            '0020_audio_ingest.sql'), encoding='utf-8').read()
    with pg_engine.begin() as c:
        c.exec_driver_sql('DROP SCHEMA public CASCADE; CREATE SCHEMA public;' + SCHEMA)
        c.exec_driver_sql(sql.replace('BEGIN;', '').replace('COMMIT;', ''))
    return pg_engine


@pytest.fixture
def audio_env(app, pg, tmp_path):
    from app.pam import pam_settings
    app.config['PAM_AUDIO_PATH'] = str(tmp_path / 'audio')
    pam_settings.forget()                      # values are cached for 30 s per process
    with patch('app.pam.audio_routes.get_pam_db_connection', side_effect=pg.connect):
        yield tmp_path
    pam_settings.forget()


def _flac_body(tmp_path, **kw):
    p = tmp_path / 'body.flac'
    make_flac(p, **kw)
    return p.read_bytes()


def _upload(client, body, name='POND_20261001_120000.wav', location=1):
    return client.post('/uk/api/pam/audio/upload', data=body,
                       headers={'X-Original-Name': quote(name), 'X-Location-Id': str(location),
                                'Content-Type': 'application/octet-stream'})


@pytest.mark.integration
def test_upload_queues_the_file(auth_client, audio_env, pg):
    body = _flac_body(audio_env)
    r = _upload(auth_client('admin'), body)
    assert r.status_code == 201, r.get_json()
    assert r.get_json()['stored_name'] == '1_20261001_120000.flac'
    inbox = os.path.join(audio_env, 'audio', 'inbox')
    assert sorted(os.listdir(inbox)) == ['1_20261001_120000.flac']      # no .part left
    assert open(os.path.join(inbox, '1_20261001_120000.flac'), 'rb').read() == body
    with pg.connect() as c:
        row = c.execute(text('SELECT original_name, status, location_id, duration_s, sample_rate, '
                             'recorded_at FROM audio_uploads')).one()
    assert row[:5] == ('POND_20261001_120000.wav', 'queued', 1, 10.0, 24000)


@pytest.mark.integration
def test_second_upload_of_the_same_file_is_a_duplicate(auth_client, audio_env):
    cl = auth_client('admin')
    body = _flac_body(audio_env)
    assert _upload(cl, body).status_code == 201
    r = _upload(cl, body)
    assert r.status_code == 409 and r.get_json()['duplicate']
    r = _upload(cl, body, name='RENAMED_20261001_120000.wav')           # same place and time
    assert r.status_code == 409
    assert len(os.listdir(os.path.join(audio_env, 'audio', 'inbox'))) == 1


@pytest.mark.integration
def test_file_already_in_the_archive_is_a_duplicate(auth_client, audio_env, pg):
    with pg.begin() as c:
        c.exec_driver_sql("INSERT INTO recordings (filename, location_id) "
                          "VALUES ('POND_20261001_120000.wav', 1)")
    r = _upload(auth_client('admin'), _flac_body(audio_env))
    assert r.status_code == 409


@pytest.mark.integration
@pytest.mark.parametrize('kw,name,loc,code', [
    ({'rate': 192000}, 'POND_20261001_120000.wav', 1, 422),             # ultrasound
    ({}, 'POND_nodate.wav', 1, 400),                                    # no time in the name
    ({}, 'POND_20261001_120000.wav', 99, 400),                          # unknown location
])
def test_bad_uploads_are_refused_and_leave_nothing(auth_client, audio_env, pg, kw, name, loc, code):
    r = _upload(auth_client('admin'), _flac_body(audio_env, **kw), name=name, location=loc)
    assert r.status_code == code
    inbox = os.path.join(audio_env, 'audio', 'inbox')
    assert not os.path.isdir(inbox) or os.listdir(inbox) == []
    with pg.connect() as c:
        assert c.execute(text('SELECT count(*) FROM audio_uploads')).scalar() == 0


@pytest.mark.integration
def test_not_a_flac_body_is_refused(auth_client, audio_env):
    r = _upload(auth_client('admin'), b'RIFF' + b'\0' * 500)
    assert r.status_code == 400
    assert os.listdir(os.path.join(audio_env, 'audio', 'inbox')) == []


@pytest.mark.integration
def test_no_room_stops_the_upload(auth_client, audio_env, pg):
    cl = auth_client('admin')
    body = _flac_body(audio_env)
    free_gb = shutil.disk_usage(audio_env).free / ai.GB
    with pg.begin() as c:
        c.exec_driver_sql("INSERT INTO pam_settings (key, value) VALUES "
                          f"('audio_min_free_gb', '{min(1000, free_gb + 50):.1f}')")
    r = _upload(cl, body)
    assert r.status_code == 507
    assert os.listdir(os.path.join(audio_env, 'audio', 'inbox')) == []


@pytest.mark.integration
def test_room_is_made_by_replacing_old_files_first(auth_client, audio_env, pg):
    """The reclaim hook is asked for the shortfall before the upload is refused."""
    free_gb = shutil.disk_usage(audio_env).free / ai.GB
    with pg.begin() as c:
        c.exec_driver_sql("INSERT INTO pam_settings (key, value) VALUES "
                          f"('audio_min_free_gb', '{min(1000, free_gb + 50):.1f}')")
    asked = []

    def reclaim(app, conn, needed):
        asked.append(needed)
        return 0
    with patch.object(ai, 'reclaim_space', reclaim):
        assert _upload(auth_client('admin'), _flac_body(audio_env)).status_code == 507
    assert len(asked) == 1 and asked[0] > 0


@pytest.mark.integration
def test_known_names_queue_retry_and_settings(auth_client, audio_env, pg):
    cl = auth_client('admin')
    body = _flac_body(audio_env)
    assert _upload(cl, body).status_code == 201
    r = cl.post('/uk/api/pam/audio/known', json={'names': ['POND_20261001_120000.wav', 'other.wav']})
    assert r.get_json()['known'] == ['POND_20261001_120000.wav']

    q = cl.get('/uk/api/pam/audio/queue').get_json()
    assert q['counts'] == {'queued': 1}
    assert q['settings'] == {'audio_min_free_gb': 10.0, 'audio_below_threshold_percent': 1.0,
                             'audio_keep_days': 14.0}
    assert q['rows'][0]['location_name'] == 'Pond' and q['free_gb'] > 0

    assert cl.post('/uk/api/pam/audio/1/retry').status_code == 404       # only failed files
    with pg.begin() as c:
        c.exec_driver_sql("UPDATE audio_uploads SET status = 'failed', error = 'boom'")
    assert cl.post('/uk/api/pam/audio/1/retry').status_code == 200
    with pg.connect() as c:
        assert c.execute(text('SELECT status, error FROM audio_uploads')).one() == ('queued', None)

    r = cl.post('/uk/api/pam/audio/settings', json={'audio_min_free_gb': '12,5', 'audio_keep_days': 7})
    assert r.status_code == 200 and r.get_json()['saved'] == {'audio_min_free_gb': 12.5,
                                                              'audio_keep_days': 7.0}
    assert cl.post('/uk/api/pam/audio/settings', json={'audio_keep_days': 500}).status_code == 400
    q = cl.get('/uk/api/pam/audio/queue').get_json()
    assert q['settings']['audio_min_free_gb'] == 12.5 and q['settings']['audio_keep_days'] == 7.0


@pytest.mark.integration
def test_page_renders_for_admin(auth_client, audio_env):
    r = auth_client('admin').get('/uk/pam/admin/audio')
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'id="audio-ingest"' in html and 'Pond' in html and 'flac_encode.js' in html


@pytest.mark.parametrize('role', ['manager', 'pam_verifier'])
def test_everything_is_admin_only(auth_client, audio_env, role):
    cl = auth_client(role)
    assert cl.get('/uk/pam/admin/audio').status_code in (302, 403)
    assert cl.get('/uk/api/pam/audio/queue').status_code in (302, 403)
    assert _upload(cl, b'x').status_code in (302, 403)
    assert cl.post('/uk/api/pam/audio/settings', json={}).status_code in (302, 403)


def test_anonymous_is_sent_away(client):
    assert client.get('/uk/pam/admin/audio').status_code in (302, 401)
    assert client.get('/uk/api/pam/audio/queue').status_code in (302, 401)


def test_hub_card_is_admin_only(auth_client):
    admin = auth_client(role='admin').get('/uk/pam')
    assert admin.status_code == 200
    assert b'/pam/admin/audio' in admin.data


def test_hub_card_is_hidden_from_managers_and_visitors(auth_client, client):
    assert b'/pam/admin/audio' not in client.get('/uk/pam').data
    manager = auth_client(role='manager', manages=True).get('/uk/pam')
    assert manager.status_code == 200
    assert b'/pam/admin/audio' not in manager.data


@pytest.mark.integration
def test_the_same_recording_with_another_extension_is_known(auth_client, audio_env, pg):
    with pg.begin() as c:
        c.exec_driver_sql("INSERT INTO recordings (filename, location_id) "
                          "VALUES ('POND_20261001_120000.wav', 1)")
    with pg.connect() as c:
        assert ai.known_names(c, ['POND_20261001_120000.flac', 'NEW_20261001_120000.flac']) == {
            'POND_20261001_120000.flac'}
